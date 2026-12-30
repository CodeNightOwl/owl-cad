# -*- coding: utf-8 -*-
"""工艺深化路由：注塑 DFM / 3D 打印摆向与切片 / 套料与 CAM / 标准件 / 公差链 /
自主 Agent / FEA 与拓扑优化·晶格 / ECAD 板壳配合 / 2D·图片导入 / 高级工程图 /
运动仿真 / 钣金成形校核与展开。"""
from __future__ import annotations

import base64
import binascii
import difflib
import json
import math
import re
import shutil
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import (
    agent, config as app_config, dfm_mold, drawing_adv, ecad, exports, fea, import2d, llm, mesh_adv, motion, nest_cam,
    params as params_mod, print3d, sheet_adv, stdparts, tolerance, topopt,
)
from ..database import get_db
from ..models import Project, ProjectSetting, User, Version, new_id, now_utc
from ..security import get_current_user
from ..service import get_owned, iso, load_json, log_activity, project_dir, version_dir
from .advanced import (
    _brief, _commit_code, _current_stl, _load_item_tris, _make_preview, _result_project, get_setting, set_setting,
)

router = APIRouter(prefix="/api", tags=["craft"])

_TOK = re.compile(r"^[a-f0-9]{8,32}$")
_MAX_STL = 80 * 1024 * 1024


# ═══════════════════════════ 公共工具 ═══════════════════════════

def _vmeta(pid: str, ver: int, db: Session | None = None) -> dict:
    mp = version_dir(pid, ver) / "meta.json"
    if mp.is_file():
        try:
            d = load_json(mp.read_text(encoding="utf-8"), {}) or {}
            if isinstance(d, dict) and d:
                return d
        except Exception:  # noqa: BLE001
            pass
    if db is not None:
        try:
            row = db.query(Version).filter(Version.project_id == pid, Version.version == int(ver)).first()
            if row is not None and row.meta:
                d = load_json(row.meta, {}) if isinstance(row.meta, str) else (row.meta or {})
                if isinstance(d, dict):
                    return d
        except Exception:  # noqa: BLE001
            pass
    return {}


def _read_ver_tris(p: Project, ver: int, path) -> "object":
    if path.stat().st_size > _MAX_STL:
        raise HTTPException(status_code=400, detail="STL 文件过大（>80MB），暂不支持该分析")
    return mesh_adv.read_stl_bytes(path.read_bytes())


def _cleanup_dirs(root, keep: int, tok: str | None = None) -> None:
    try:
        dirs = sorted([d for d in root.iterdir() if d.is_dir()], key=lambda d: d.stat().st_mtime)
    except OSError:
        return
    for d in dirs[:-keep]:
        if tok is not None and d.name == tok:
            continue
        shutil.rmtree(d, ignore_errors=True)


def _cleanup_files(root, keep: int, tok: str | None = None, suffix: str | None = None) -> None:
    try:
        files = sorted([f for f in root.iterdir() if f.is_file() and (suffix is None or f.name.endswith(suffix))],
                       key=lambda f: f.stat().st_mtime)
    except OSError:
        return
    for f in files[:-keep]:
        if tok is not None and f.name.startswith(tok):
            continue
        try:
            f.unlink()
        except OSError:
            pass


def _preview_from_dir(p: Project, tok: str, meta: dict, step: bool = False) -> dict:
    base = "/api/projects/%s/previews/%s" % (p.id, tok)
    return {"token": tok, "stl_url": base + "/model.stl", "step_url": (base + "/model.step") if step else "",
            "meta": _brief(meta)}


def _save_mesh_preview(p: Project, tris, meta: dict) -> dict:
    root = project_dir(p.id) / "previews"
    root.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    out = root / tok
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.stl").write_bytes(mesh_adv.write_stl_bytes(tris))
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    _cleanup_dirs(root, 6, tok)
    return _preview_from_dir(p, tok, meta, step=False)


def _cd(filename: str, ascii_name: str, download: bool = True) -> dict:
    kind = "attachment" if download else "inline"
    return {"Content-Disposition": "%s; filename=\"%s\"; filename*=UTF-8''%s" % (kind, ascii_name, quote(filename, safe=""))}


def _serve(path, media: str, filename: str, ascii_name: str, download: bool = True):
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    if download:
        return FileResponse(str(path), media_type=media, headers=_cd(filename, ascii_name, True))
    return FileResponse(str(path), media_type=media, headers={"Cache-Control": "no-store"})


def _b64(data: str) -> bytes:
    s = (data or "").strip()
    if "," in s and s.startswith("data:"):
        s = s.split(",", 1)[1]
    s = re.sub(r"\s+", "", s)
    try:
        return base64.b64decode(s, validate=False)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(status_code=400, detail="Base64 数据无效：%s" % str(e)[:60])


def _project_tmp(pid: str, kind: str, name: str):
    root = project_dir(pid) / kind
    root.mkdir(parents=True, exist_ok=True)
    return root / name


# ═══════════════════════════ ① 注塑 DFM ═══════════════════════════

class DfmIn(BaseModel):
    draft_min: float = 1.0
    max_wall: float = 4.0
    min_wall: float = 0.8
    version: int | None = None


@router.post("/projects/{pid}/dfm/mold")
def dfm_mold_analyze(pid: str, data: DfmIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, data.version)
    tris = _read_ver_tris(p, ver, path)
    meta = _vmeta(p.id, ver, db)
    res = dfm_mold.analyze(tris, meta, draft_min=data.draft_min, max_wall=data.max_wall, min_wall=data.min_wall)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "DFM 分析失败")
    res["version"] = ver
    return res


# ═══════════════════════════ ② 3D 打印 ═══════════════════════════

@router.get("/projects/{pid}/print3d/slicers")
def print3d_slicers(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    return {"ok": True, "slicers": print3d.find_slicers()}


class PrintAnalyzeIn(BaseModel):
    version: int | None = None
    limit: int = 24


@router.post("/projects/{pid}/print3d/analyze")
def print3d_analyze(pid: str, data: PrintAnalyzeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, data.version)
    tris = _read_ver_tris(p, ver, path)
    res = print3d.orient_analysis(tris, limit=max(4, min(24, int(data.limit or 24))))
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "摆向分析失败")
    res.pop("best_tris", None)
    if res.get("center") is not None:
        res["center"] = [round(float(x), 3) for x in res["center"]]
    res["slicers"] = print3d.find_slicers()
    res["version"] = ver
    return res


class PrintSliceIn(BaseModel):
    slicer: str | None = None
    version: int | None = None


@router.post("/projects/{pid}/print3d/slice")
def print3d_slice(pid: str, data: PrintSliceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, data.version)
    res = print3d.slice_stl(str(path), data.slicer)
    res["version"] = ver
    return res


# ═══════════════════════════ ③ 套料与 CAM ═══════════════════════════

def _dxf_source_file(p: Project, data) -> tuple:
    """返回 (dxf_path, rel_path 或 None, version 或 None)。"""
    if data.dxf_b64:
        tok = new_id()
        f = _project_tmp(p.id, "nest", "src_%s.dxf" % tok)
        f.write_bytes(_b64(data.dxf_b64))
        return f, "nest/" + f.name, None
    if (data.dxf_text or "").strip():
        tok = new_id()
        f = _project_tmp(p.id, "nest", "src_%s.dxf" % tok)
        f.write_text(data.dxf_text, encoding="utf-8")
        return f, "nest/" + f.name, None
    ver = int(data.version or p.current_version or 1)
    f = version_dir(p.id, ver) / "flat.dxf"
    if not f.is_file():
        raise HTTPException(status_code=404, detail="该版本没有展开/平面 DXF（仅钣金、板类等平面零件可用）")
    return f, None, ver


class NestIn(BaseModel):
    dxf_text: str = ""
    dxf_b64: str = ""
    sheet_w: float = 300.0
    sheet_h: float = 200.0
    gap: float = 3.0
    margin: float = 5.0
    allow_rotate: bool = True
    qty: int = 1
    qtys: list[int] | None = None
    max_sheets: int = 5
    version: int | None = None


@router.post("/projects/{pid}/nest")
def nest_run(pid: str, data: NestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    dxf_path, rel, ver = _dxf_source_file(p, data)
    try:
        raw = nest_cam.read_dxf_polylines(str(dxf_path))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="DXF 读取失败：%s" % str(e)[:160])
    parts = nest_cam.classify_parts(raw.get("loops") or [])
    if not parts:
        raise HTTPException(status_code=400, detail="DXF 中没有闭合轮廓，无法套料")
    sw = max(20.0, min(6000.0, float(data.sheet_w or 300.0)))
    sh = max(20.0, min(6000.0, float(data.sheet_h or 200.0)))
    qtys = [max(0, min(500, int(q))) for q in data.qtys] if data.qtys else None
    if qtys is not None and len(qtys) != len(parts):
        qtys = None
    res = nest_cam.nest(parts, sw, sh, gap=max(0.0, float(data.gap or 0.0)), margin=max(0.0, float(data.margin or 0.0)),
                        allow_rotate=bool(data.allow_rotate), qty=max(1, min(500, int(data.qty or 1))), qtys=qtys,
                        max_sheets=max(1, min(10, int(data.max_sheets or 5))))
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "套料失败")
    tok = new_id()
    root = _project_tmp(p.id, "nest", tok + ".svg")
    root.write_text(nest_cam.nest_svg(res, "套料排版 · " + p.name), encoding="utf-8")
    (root.parent / (tok + ".dxf")).write_text(nest_cam.nest_dxf(res), encoding="utf-8")
    _cleanup_files(root.parent, 12, tok)
    params = {"sheet_w": sw, "sheet_h": sh, "gap": float(data.gap or 0.0), "margin": float(data.margin or 0.0),
              "allow_rotate": bool(data.allow_rotate), "qty": max(1, min(500, int(data.qty or 1))), "qtys": qtys,
              "max_sheets": max(1, min(10, int(data.max_sheets or 5)))}
    rec = {"dxf_path": rel, "version": ver, "params": params, "token": tok, "created_at": iso(now_utc())}
    set_setting(db, p.id, "nest", rec)
    base = "/api/projects/%s/nest" % p.id
    out = nest_cam._public_nest(res)
    return {"ok": True, "token": tok, "version": ver, "svg_url": base + "/" + tok + ".svg",
            "dxf_url": base + "/" + tok + ".dxf", "result": out, "svg": root.read_text(encoding="utf-8"),
            "record": rec}


@router.get("/projects/{pid}/nest/{token}.svg")
def nest_svg_get(pid: str, token: str, download: bool = Query(False), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "nest" / (token + ".svg")
    return _serve(f, "image/svg+xml", "%s-套料-%s.svg" % (p.name, token[:4]), "nest-%s.svg" % token, download)


@router.get("/projects/{pid}/nest/{token}.dxf")
def nest_dxf_get(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "nest" / (token + ".dxf")
    return _serve(f, "application/dxf", "%s-套料-%s.dxf" % (p.name, token[:4]), "nest-%s.dxf" % token, download)


class CamIn(BaseModel):
    source: str = "nest"           # nest | version | dxf
    dxf_text: str = ""
    dxf_b64: str = ""
    version: int | None = None
    tool_d: float = 3.175
    depth: float = 3.0
    stepdown: float = 1.5
    feed: float = 600.0
    plunge: float = 200.0
    safe_z: float = 5.0
    spindle: int = 10000
    post: str = "grbl"


@router.post("/projects/{pid}/cam")
def cam_post(pid: str, data: CamIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    src = (data.source or "nest").lower()
    kw = {"tool_d": max(0.2, min(20.0, float(data.tool_d or 3.175))), "depth": max(0.1, min(200.0, float(data.depth or 3.0))),
          "stepdown": max(0.05, min(100.0, float(data.stepdown or 1.5))), "feed": max(10.0, float(data.feed or 600.0)),
          "plunge": max(10.0, float(data.plunge or 200.0)), "safe_z": max(0.5, float(data.safe_z or 5.0)),
          "spindle": max(1000, min(60000, int(data.spindle or 10000))), "post": (data.post or "grbl").lower()}
    if kw["post"] not in ("grbl", "linuxcnc", "marlin"):
        kw["post"] = "grbl"
    try:
        if src == "nest":
            rec = get_setting(db, p.id, "nest", None)
            if not rec:
                raise HTTPException(status_code=400, detail="还没有套料结果，请先执行套料排版")
            if rec.get("dxf_path"):
                dxf_path = project_dir(p.id) / rec["dxf_path"]
            else:
                dxf_path = version_dir(p.id, int(rec.get("version") or 1)) / "flat.dxf"
            if not dxf_path.is_file():
                raise HTTPException(status_code=404, detail="套料源 DXF 已失效，请重新套料")
            raw = nest_cam.read_dxf_polylines(str(dxf_path))
            parts = nest_cam.classify_parts(raw.get("loops") or [])
            pr = rec.get("params") or {}
            nested = nest_cam.nest(parts, float(pr.get("sheet_w", 300.0)), float(pr.get("sheet_h", 200.0)),
                                   gap=float(pr.get("gap", 3.0)), margin=float(pr.get("margin", 5.0)),
                                   allow_rotate=bool(pr.get("allow_rotate", True)), qty=int(pr.get("qty", 1)),
                                   qtys=pr.get("qtys"), max_sheets=int(pr.get("max_sheets", 5)))
            if not nested.get("ok"):
                raise HTTPException(status_code=400, detail=nested.get("error") or "套料失败")
            payload = nested
        elif src == "version":
            ver = int(data.version or p.current_version or 1)
            f = version_dir(p.id, ver) / "flat.dxf"
            if not f.is_file():
                raise HTTPException(status_code=404, detail="该版本没有展开/平面 DXF")
            payload = nest_cam.read_dxf_polylines(str(f))
        else:
            if data.dxf_b64:
                f = _project_tmp(p.id, "nest", "src_%s.dxf" % new_id())
                f.write_bytes(_b64(data.dxf_b64))
            elif (data.dxf_text or "").strip():
                f = _project_tmp(p.id, "nest", "src_%s.dxf" % new_id())
                f.write_text(data.dxf_text, encoding="utf-8")
            else:
                raise HTTPException(status_code=400, detail="请提供 DXF 文件或文本")
            payload = nest_cam.read_dxf_polylines(str(f))
        g = nest_cam.cam_toolpaths(payload, **kw)
        if not g.get("ok"):
            raise HTTPException(status_code=400, detail=g.get("error") or "刀路生成失败")
        svg = nest_cam.toolpath_svg(payload, g, "刀路预览 · " + p.name)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="刀路生成失败：%s" % str(e)[:160])
    tok = new_id()
    root = _project_tmp(p.id, "cam", tok + ".nc")
    root.write_text(g["gcode"], encoding="utf-8")
    _cleanup_files(root.parent, 8, tok)
    info = {k: v for k, v in g.items() if k != "gcode"}
    return {"ok": True, "token": tok, "info": info, "params": kw, "source": src, "gcode": g["gcode"],
            "svg": svg, "nc_url": "/api/projects/%s/cam/%s.nc" % (p.id, tok)}


@router.get("/projects/{pid}/cam/{token}.nc")
def cam_nc(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "cam" / (token + ".nc")
    return _serve(f, "text/plain; charset=utf-8", "%s-%s.nc" % (p.name, token[:4]), "toolpath-%s.nc" % token, download)


# ═══════════════════════════ ④ 标准件库 ═══════════════════════════

@router.get("/projects/{pid}/stdparts")
def stdparts_catalog(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    return stdparts.catalog()


class StdPartIn(BaseModel):
    group: str
    size: str = ""
    length: float | None = None
    params: dict = Field(default_factory=dict)
    module: float | None = None
    teeth: int | None = None
    width: float | None = None
    bore: float | None = None
    apply: bool = False


@router.post("/projects/{pid}/stdparts")
def stdparts_build(pid: str, data: StdPartIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    params = dict(data.params or {})
    for k in ("module", "teeth", "width", "bore"):
        v = getattr(data, k, None)
        if v is not None:
            params.setdefault(k, v)
    try:
        code, spec = stdparts.build_code(data.group, data.size, data.length, **params)
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail="无效的标准件规格：%s" % str(e)[:80])
    preview = _make_preview(p, code)
    if data.apply:
        v = _commit_code(db, p, code, "标准件：" + spec, "stdparts", spec=json.dumps({"stdparts": {"group": data.group, "spec": spec}}, ensure_ascii=False))
        log_activity(db, user, "stdparts", "插入标准件：%s（%s）" % (spec, p.name), pid)
        return _result_project(db, p, v, {"preview": preview, "spec": spec, "stdpart": {"group": data.group, "text": spec}})
    return {"ok": True, "code": code, "spec": spec, "preview": preview}


# ═══════════════════════════ ⑤ 公差链分析 ═══════════════════════════

class ToleranceIn(BaseModel):
    stack: dict | list
    samples: int = 20000
    seed: int = 20240101


@router.post("/projects/{pid}/tolerance")
def tolerance_run(pid: str, data: ToleranceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    try:
        res = tolerance.analyze(data.stack, samples=max(1000, min(200000, int(data.samples or 20000))), seed=int(data.seed or 20240101))
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    res["summary"] = tolerance.summary_text(res)
    return res


# ═══════════════════════════ ⑥ 自主设计 Agent ═══════════════════════════

class AgentIn(BaseModel):
    goal: str
    max_rounds: int = 3
    apply: bool = False


@router.post("/projects/{pid}/agent")
def agent_run(pid: str, data: AgentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    goal = (data.goal or "").strip()
    if not goal:
        raise HTTPException(status_code=400, detail="请填写设计目标")
    if len(goal) > 1000:
        raise HTTPException(status_code=400, detail="设计目标过长（≤1000 字）")
    max_rounds = max(1, min(5, int(data.max_rounds or 3)))
    root = project_dir(p.id) / "previews"
    root.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    out_root = root / tok
    out_root.mkdir(parents=True, exist_ok=True)
    try:
        res = agent.run_agent(p, goal, max_rounds=max_rounds, out_root=str(out_root))
    except ValueError as e:
        shutil.rmtree(out_root, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(e)[:160])
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(out_root, ignore_errors=True)
        raise HTTPException(status_code=500, detail="Agent 运行出错：%s" % str(e)[:160])
    if not res.get("ok"):
        shutil.rmtree(out_root, ignore_errors=True)
        return {"ok": False, "error": res.get("error") or "Agent 未产出可用模型", "rounds": res.get("rounds") or [],
                "stopped": res.get("stopped") or "", "code": "", "meta": None, "preview": None, "diff": ""}
    # 把最佳结果目录的内容搬到 previews/<tok>/
    src = res.get("dir")
    try:
        if src and str(src) != str(out_root):
            # src 可能是 out_root/rN 或版本目录
            from pathlib import Path as _P
            sdir = _P(src)
            if sdir.is_dir():
                for f in ("model.stl", "model.step"):
                    if (sdir / f).is_file():
                        shutil.copy2(str(sdir / f), str(out_root / f))
        for d in list(out_root.iterdir()):
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
        meta = res.get("meta") or {}
        if not (out_root / "meta.json").is_file():
            (out_root / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        if not (out_root / "model.stl").is_file():
            raise RuntimeError("结果目录缺少 model.stl")
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(out_root, ignore_errors=True)
        raise HTTPException(status_code=500, detail="Agent 结果整理失败：%s" % str(e)[:160])
    _cleanup_dirs(root, 6, tok)
    meta = res.get("meta") or {}
    preview = _preview_from_dir(p, tok, meta, step=(out_root / "model.step").is_file())
    old = p.code or ""
    new = res.get("code") or ""
    diff_lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), fromfile="当前版本", tofile="Agent 结果", lineterm="", n=2))
    diff = "\n".join(diff_lines[:400])
    out = {"ok": True, "code": new, "diff": diff, "diff_truncated": len(diff_lines) > 400, "meta": _brief(meta),
           "rounds": res.get("rounds") or [], "stopped": res.get("stopped") or "", "duration_s": res.get("duration_s") or 0,
           "preview": preview}
    if data.apply:
        v = _commit_code(db, p, new, "AI Agent：" + goal[:60], "agent")
        log_activity(db, user, "agent", "Agent 设计：%s（%s）" % (goal[:40], p.name), pid)
        out.update(_result_project(db, p, v, {"preview": preview, "agent": {"goal": goal, "rounds": res.get("rounds") or [], "stopped": res.get("stopped") or ""}}))
        out["ok"] = True
    return out


# ═══════════════════════════ ⑦ FEA / 拓扑优化 / 晶格 ═══════════════════════════

@router.get("/projects/{pid}/fea/materials")
def fea_materials(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    mats = []
    for k, m in fea.MATERIALS.items():
        mats.append({"key": k, "name": m["name"], "kind": m["kind"], "E": m["E"], "nu": m["nu"], "yield": m["yield"], "rho": m["rho"]})
    return {"ok": True, "materials": mats, "faces": list(fea.FACES)}


class FeaIn(BaseModel):
    material: str = "pla"
    fixed: str = "auto"
    load_face: str = "auto"
    force: list[float] = Field(default_factory=lambda: [0.0, 0.0, -10.0])
    max_elems: int = 1200
    gravity: float = 0.0
    version: int | None = None


@router.post("/projects/{pid}/fea")
def fea_run(pid: str, data: FeaIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if data.material not in fea.MATERIALS:
        raise HTTPException(status_code=400, detail="未知材料：%s" % str(data.material)[:30])
    ver, path = _current_stl(db, p, data.version)
    tris = _read_ver_tris(p, ver, path)
    f = data.force if isinstance(data.force, (list, tuple)) and len(data.force) == 3 else (0, 0, -10)
    try:
        res = fea.analyze(tris, material_key=data.material, fixed=data.fixed, load_face=data.load_face, force=tuple(f),
                          max_elems=max(100, min(3000, int(data.max_elems or 1200))), gravity=max(0.0, float(data.gravity or 0.0)))
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "有限元分析失败")
    res["version"] = ver
    return res


class TopoptIn(BaseModel):
    vol_frac: float = 0.4
    material: str = "pla"
    fixed: str = "x-"
    load_face: str = "auto"
    force: list[float] = Field(default_factory=lambda: [0.0, 0.0, -10.0])
    max_elems: int = 900
    iterations: int = 18
    penalty: float = 3.0
    filter_r: float = 1.6
    move: float = 0.2
    cutoff: float = 0.5
    gravity: float = 0.0
    version: int | None = None


@router.post("/projects/{pid}/topopt")
def topopt_run(pid: str, data: TopoptIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if data.material not in fea.MATERIALS:
        raise HTTPException(status_code=400, detail="未知材料：%s" % str(data.material)[:30])
    ver, path = _current_stl(db, p, data.version)
    tris = _read_ver_tris(p, ver, path)
    f = data.force if isinstance(data.force, (list, tuple)) and len(data.force) == 3 else (0, 0, -10)
    try:
        res = topopt.simp(tris, vol_frac=data.vol_frac, material_key=data.material, fixed=data.fixed, load_face=data.load_face,
                          force=tuple(f), max_elems=max(100, min(2000, int(data.max_elems or 900))),
                          iterations=max(3, min(60, int(data.iterations or 18))), penalty=max(1.5, min(5.0, float(data.penalty or 3.0))),
                          filter_r=max(0.5, min(4.0, float(data.filter_r or 1.6))), move=max(0.05, min(0.5, float(data.move or 0.2))),
                          cutoff=max(0.1, min(0.95, float(data.cutoff or 0.5))), gravity=max(0.0, float(data.gravity or 0.0)))
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "拓扑优化失败")
    out_tris = res.pop("tris", None)
    res.pop("_density", None)
    if out_tris is None or len(out_tris) == 0:
        raise HTTPException(status_code=400, detail="未提取出实体，请降低 cutoff 或提高体积分数后重试")
    meta = import2d.mesh_meta(out_tris, {"name": p.name + "-topopt", "topopt": True})
    preview = _save_mesh_preview(p, out_tris, meta)
    res["version"] = ver
    return {"ok": True, "result": res, "preview": preview}


class LatticeIn(BaseModel):
    kind: str = "gyroid"
    cell: float = 12.0
    thickness: float = 1.5
    max_dim: int = 44
    version: int | None = None


@router.post("/projects/{pid}/lattice")
def lattice_run(pid: str, data: LatticeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, data.version)
    tris = _read_ver_tris(p, ver, path)
    try:
        res = topopt.lattice(tris, kind=data.kind, cell=max(2.0, min(80.0, float(data.cell or 12.0))),
                             thickness=max(0.3, min(20.0, float(data.thickness or 1.5))),
                             max_dim=max(12, min(90, int(data.max_dim or 44))))
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "晶格填充失败")
    out_tris = res.pop("tris", None)
    if out_tris is None or len(out_tris) == 0:
        raise HTTPException(status_code=400, detail="晶格为空：请减小晶胞尺寸或增加壁厚")
    meta = import2d.mesh_meta(out_tris, {"name": p.name + "-lattice", "lattice": True})
    preview = _save_mesh_preview(p, out_tris, meta)
    res["version"] = ver
    return {"ok": True, "result": res, "preview": preview}


# ═══════════════════════════ ⑧ ECAD 板壳配合 ═══════════════════════════

@router.get("/projects/{pid}/ecad")
def ecad_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    saved = get_setting(db, p.id, "ecad", None) or {}
    text = saved.get("text") or ""
    out = {"ok": True, "saved": bool(text), "demo": bool(saved.get("demo")), "pcb": None,
           "enclosure": saved.get("enclosure"), "clearance": saved.get("clearance", 0.5),
           "standoff": saved.get("standoff"), "wall": saved.get("wall", 2.0)}
    if text:
        try:
            out["pcb"] = ecad.parse_kicad_pcb(text, saved.get("heights"))
        except Exception as e:  # noqa: BLE001
            out["error"] = "已保存的 PCB 文件解析失败：%s" % str(e)[:120]
    return out


class EcadTextIn(BaseModel):
    text: str
    heights: dict | None = None
    demo: bool = False


@router.post("/projects/{pid}/ecad/parse")
def ecad_parse(pid: str, data: EcadTextIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    text = data.text or ""
    if not text.strip():
        raise HTTPException(status_code=400, detail="请粘贴 KiCad .kicad_pcb 文本内容")
    if len(text) > 4 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件过大（>4MB）")
    try:
        pcb = ecad.parse_kicad_pcb(text, data.heights)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    set_setting(db, p.id, "ecad", {"text": text, "demo": bool(data.demo), "heights": data.heights})
    return {"ok": True, "pcb": pcb, "demo": bool(data.demo)}


@router.post("/projects/{pid}/ecad/demo")
def ecad_demo(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    text = ecad.demo_pcb()
    pcb = ecad.parse_kicad_pcb(text)
    set_setting(db, p.id, "ecad", {"text": text, "demo": True})
    return {"ok": True, "pcb": pcb, "demo": True}


class EcadAnalyzeIn(BaseModel):
    enclosure: dict | list | None = None
    clearance: float = 0.5
    standoff: float | None = None
    wall: float = 2.0
    heights: dict | None = None


@router.post("/projects/{pid}/ecad/analyze")
def ecad_analyze(pid: str, data: EcadAnalyzeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    saved = get_setting(db, p.id, "ecad", None) or {}
    text = saved.get("text") or ""
    if not text:
        raise HTTPException(status_code=400, detail="请先导入 KiCad PCB 文件或加载演示板")
    try:
        pcb = ecad.parse_kicad_pcb(text, data.heights or saved.get("heights"))
        res = ecad.analyze_integration(pcb, data.enclosure, clearance=max(0.0, float(data.clearance if data.clearance is not None else 0.5)),
                                       standoff=data.standoff, wall=max(0.2, float(data.wall or 2.0)))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    saved["enclosure"] = data.enclosure
    saved["clearance"] = float(data.clearance if data.clearance is not None else 0.5)
    saved["standoff"] = data.standoff
    saved["wall"] = max(0.2, float(data.wall or 2.0))
    set_setting(db, p.id, "ecad", saved)
    return {"ok": True, "result": res}


def _ecad_pcb(db, p: Project) -> dict:
    saved = get_setting(db, p.id, "ecad", None) or {}
    text = saved.get("text") or ""
    if not text:
        raise HTTPException(status_code=404, detail="尚未导入 PCB 文件")
    try:
        return ecad.parse_kicad_pcb(text, saved.get("heights"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])


@router.get("/projects/{pid}/ecad/board.dxf")
def ecad_board_dxf(pid: str, download: bool = Query(True), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    pcb = _ecad_pcb(db, p)
    content = ecad.board_to_dxf(pcb)
    return Response(content=content.encode("utf-8"), media_type="application/dxf", headers=_cd("%s-PCB板框.dxf" % p.name, "pcb-board.dxf", download))


@router.get("/projects/{pid}/ecad/board.svg")
def ecad_board_svg(pid: str, download: bool = Query(False), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    pcb = _ecad_pcb(db, p)
    content = ecad.board_to_svg(pcb, p.name)
    return Response(content=content, media_type="image/svg+xml; charset=utf-8", headers=_cd("%s-PCB板框.svg" % p.name, "pcb-board.svg", download))


# ═══════════════════════════ ⑨ 2D 轮廓 / 图片导入 ═══════════════════════════

def _parse_2d(pid: str, data) -> dict:
    kind = (data.kind or "svg").lower()
    if kind == "dxf" or (data.dxf_b64 or "").strip() or (data.text or "").lstrip().startswith("0\nSECTION"):
        if data.dxf_b64:
            raw = _b64(data.dxf_b64)
            f = _project_tmp(pid, "import", "u_%s.dxf" % new_id())
            f.write_bytes(raw)
        else:
            txt = data.text or ""
            if not txt.strip():
                raise HTTPException(status_code=400, detail="请提供 DXF 文件或文本")
            f = _project_tmp(pid, "import", "u_%s.dxf" % new_id())
            f.write_text(txt, encoding="utf-8")
        try:
            parsed = import2d.parse_dxf_file(str(f))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)[:200])
        parsed.setdefault("warnings", [])
        parsed["kind"] = "dxf"
        return parsed
    txt = data.text or ""
    if not txt.strip():
        raise HTTPException(status_code=400, detail="请提供 SVG 文件或文本")
    try:
        parsed = import2d.parse_svg(txt)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    parsed["kind"] = "svg"
    return parsed


class Import2dIn(BaseModel):
    kind: str = "svg"
    text: str = ""
    dxf_b64: str = ""
    thickness: float = 5.0
    name: str = ""
    apply: bool = False


@router.post("/projects/{pid}/import/2d")
def import_2d(pid: str, data: Import2dIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    parsed = _parse_2d(pid, data)
    loops = parsed.get("loops") or []
    if not loops:
        raise HTTPException(status_code=400, detail="未找到闭合轮廓（支持 SVG 的 path/polygon/polyline/rect/circle/ellipse 与 DXF 的闭合多段线/圆/弧）")
    if len(loops) > 200:
        raise HTTPException(status_code=400, detail="轮廓数量过多（>200），请先简化图形")
    try:
        code, info = import2d.loops_to_code(loops, thickness=max(0.2, min(200.0, float(data.thickness or 5.0))),
                                            name=(data.name or p.name or "导入轮廓")[:40])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="轮廓生成脚本失败：%s" % str(e)[:160])
    preview = _make_preview(p, code)
    out = {"ok": True, "code": code, "info": info, "warnings": parsed.get("warnings") or [],
           "size": parsed.get("size"), "loops": len(loops), "opens": len(parsed.get("opens") or []),
           "kind": parsed.get("kind"), "preview": preview}
    if data.apply:
        v = _commit_code(db, p, code, "2D 导入：%d 个轮廓" % len(loops), "import2d")
        log_activity(db, user, "import2d", "导入 2D 轮廓：%s（%d 个轮廓）" % (p.name, len(loops)), pid)
        out.update(_result_project(db, p, v, {"preview": preview, "import": {"loops": len(loops), "info": info}}))
        out["ok"] = True
    return out


def _decode_image(data_url: str) -> tuple[bytes, str]:
    s = (data_url or "").strip()
    mime = "image/png"
    if s.startswith("data:"):
        head, _, s = s.partition(",")
        mm = re.search(r"data:([^;,]+)", head)
        if mm:
            mime = mm.group(1)
    if not s:
        raise HTTPException(status_code=400, detail="缺少图片数据")
    raw = _b64(s)
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片过大（>12MB）")
    return raw, mime


class ImageIn(BaseModel):
    image: str
    mode: str = "relief"
    width_mm: float = 60.0
    max_height: float = 3.0
    base: float = 1.0
    max_px: int = 72
    threshold: float | None = None
    invert: bool = False
    name: str = ""


def _image_preview(p: Project, raw: bytes, mode: str, width_mm: float, max_height: float, base: float, max_px: int,
                   threshold: float | None, invert: bool) -> tuple[dict, dict]:
    mode = mode if mode in ("relief", "plate") else "relief"
    try:
        tris, info = import2d.image_to_mesh(raw, mode=mode, width_mm=max(5.0, min(2000.0, float(width_mm or 60.0))),
                                            max_height=max(0.1, min(100.0, float(max_height or 3.0))),
                                            base=max(0.2, min(50.0, float(base or 1.0))),
                                            max_px=max(16, min(160, int(max_px or 72))), threshold=threshold, invert=bool(invert))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="图片处理失败：%s" % str(e)[:160])
    meta = import2d.mesh_meta(tris, {"name": p.name + "-image"})
    preview = _save_mesh_preview(p, tris, meta)
    return info, preview


@router.post("/projects/{pid}/image-to-model")
def image_to_model(pid: str, data: ImageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    raw, _mime = _decode_image(data.image)
    info, preview = _image_preview(p, raw, data.mode, data.width_mm, data.max_height, data.base, data.max_px, data.threshold, data.invert)
    return {"ok": True, "info": info, "preview": preview}


VISION_SYSTEM = "你是 CAD 造型助手，擅长从图片判断三维浮雕/铭牌模型的最佳参数。只输出一个 JSON 对象，不要输出其他文字。"
VISION_PROMPT = (
    "用户上传了一张图片，希望生成为可 3D 打印的浮雕或铭牌模型。请判断最适合的处理方式并给出参数，输出 JSON：\n"
    '{"reply": "给用户的中文建议（≤120 字，说明识别到的内容与推荐参数）", '
    '"mode": "relief" 或 "plate"（照片/灰度图/连续图案用 relief 高度浮雕；文字/Logo/黑白印章/铭牌用 plate 平面凸起）, '
    '"width_mm": 20~300 的模型宽度, "max_height": 0.3~20（浮雕/凸起高度）, "base": 0.5~5（底板厚度）, '
    '"invert": true 或 false（是否反转明暗）, "threshold": 仅 plate 使用，0~255 的阈值或 null 表示自动}\n'
    "用户补充要求：%s"
)


class AiImageIn(BaseModel):
    image: str
    message: str = ""


@router.post("/projects/{pid}/ai/image-to-model")
def ai_image_to_model(pid: str, data: AiImageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    raw, mime = _decode_image(data.image)
    ai = app_config.load_ai_config()
    if not ai.get("url") or not ai.get("api_key"):
        raise HTTPException(status_code=400, detail="AI 接口未配置，请先在设置中配置 AI 接口，或使用本地图片转模型")
    data_url = "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))
    try:
        res = llm.llm_vision(VISION_PROMPT % ((data.message or "无")[:300]), data_url, system=VISION_SYSTEM, max_tokens=600, json_mode=False)
    except RuntimeError as e:
        msg = str(e)
        raise HTTPException(status_code=400 if "未配置" in msg else 502, detail=msg[:240])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="视觉模型调用失败：%s" % str(e)[:200])
    if not isinstance(res, dict):
        res = {}
    mode = str(res.get("mode") or "relief").lower()
    mode = mode if mode in ("relief", "plate") else "relief"

    def _f(key, default, lo, hi):
        try:
            v = float(res.get(key, default))
        except (TypeError, ValueError):
            v = default
        return max(lo, min(hi, v))

    width_mm = _f("width_mm", 60.0, 10.0, 300.0)
    max_height = _f("max_height", 3.0, 0.3, 20.0)
    base = _f("base", 1.0, 0.5, 5.0)
    invert = bool(res.get("invert", False))
    threshold = None
    if mode == "plate" and res.get("threshold") is not None:
        try:
            threshold = max(1.0, min(254.0, float(res["threshold"])))
        except (TypeError, ValueError):
            threshold = None
    reply = str(res.get("reply") or "").strip()[:300] or "已根据图片推荐参数生成模型"
    info, preview = _image_preview(p, raw, mode, width_mm, max_height, base, 72, threshold, invert)
    params = {"mode": mode, "width_mm": round(width_mm, 1), "max_height": round(max_height, 2), "base": round(base, 2),
              "invert": invert, "threshold": round(threshold, 1) if threshold is not None else None, "max_px": 72}
    return {"ok": True, "reply": reply, "params": params, "info": info, "preview": preview}


# ═══════════════════════════ ⑩ 高级工程图 ═══════════════════════════

def _dw_inputs(db, p: Project, version):
    ver, path = _current_stl(db, p, version)
    tris = _read_ver_tris(p, ver, path)
    meta = dict(_vmeta(p.id, ver, db) or {})
    if not meta.get("name"):
        meta["name"] = p.name
    if not meta.get("category"):
        meta["category"] = p.category
    return ver, tris, meta


def _dw_saved_spec(db, p: Project, override: dict | None) -> dict:
    saved = get_setting(db, p.id, "drawing_adv", {}) or {}
    base = override if override is not None else saved.get("spec")
    return drawing_adv.merge_spec(base, p.name)


def _tris_ranges(tris) -> dict:
    """模型在 X/Y/Z 三个方向的坐标范围（剖切位置的可选区间）。"""
    try:
        if tris is None or len(tris) == 0:
            return {}
        allp = tris.reshape(-1, 3)
        bmin, bmax = allp.min(axis=0), allp.max(axis=0)
        return {k: [round(float(bmin[i]), 3), round(float(bmax[i]), 3)] for i, k in enumerate(("x", "y", "z"))}
    except Exception:  # noqa: BLE001
        return {}


@router.get("/projects/{pid}/drawing-adv")
def drawing_adv_get(pid: str, version: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    spec = _dw_saved_spec(db, p, None)
    ranges: dict = {}
    ver = int(version or p.current_version or 1)
    try:
        ver, tris, _meta = _dw_inputs(db, p, version)
        ranges = _tris_ranges(tris)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "spec": spec, "default": drawing_adv.default_spec(p.name),
            "views": [{"key": k, "name": v} for k, v in drawing_adv.resolve_view_names((spec or {}).get("projection")).items()],
            "scales": drawing_adv.STD_SCALES, "version": ver, "ranges": ranges}


class DrawingAdvIn(BaseModel):
    spec: dict | None = None
    version: int | None = None


@router.post("/projects/{pid}/drawing-adv")
def drawing_adv_build(pid: str, data: DrawingAdvIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    spec = _dw_saved_spec(db, p, data.spec)
    if data.spec is not None:
        set_setting(db, p.id, "drawing_adv", {"spec": spec})
    ver, tris, meta = _dw_inputs(db, p, data.version)
    dw = drawing_adv.build_drawing(tris, meta, spec)
    sheets = drawing_adv.compose_sheets(dw)
    svg = drawing_adv.drawing_svg(dw, sheets)
    dxf = drawing_adv.drawing_dxf(dw, sheets)
    folder = project_dir(p.id) / "drawing_adv"
    folder.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    (folder / (tok + ".svg")).write_text(svg, encoding="utf-8")
    (folder / (tok + ".dxf")).write_text(dxf, encoding="utf-8")
    for sfx in (".svg", ".dxf", ".pdf"):
        _cleanup_files(folder, 8, tok, sfx)
    base = "/api/projects/%s/drawing-adv" % p.id
    return {"ok": True, "token": tok, "version": ver, "svg_url": base + "/preview/" + tok + ".svg", "dxf_url": base + "/preview/" + tok + ".dxf",
            "pdf_url": base + "/preview/" + tok + ".pdf",
            "pages": [{"index": s["index"], "title": s.get("title") or ("第 %d 页" % s["index"])} for s in sheets],
            "title": dw["title"], "holes": dw["holes"], "gdt": dw["gdt"], "bom": dw["bom"], "view_order": dw["view_order"],
            "section": dw["section"], "section_error": dw.get("section_error"), "detail": dw["detail"],
            "edge_count": dw["edge_count"], "spec": dw["spec"], "svg": svg,
            "ranges": _tris_ranges(tris), "bbox": dw["bbox"], "bmin": dw["bmin"], "bmax": dw["bmax"]}


@router.get("/projects/{pid}/drawing-adv.svg")
def drawing_adv_svg(pid: str, version: int | None = None, download: bool = Query(False), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    spec = _dw_saved_spec(db, p, None)
    ver, tris, meta = _dw_inputs(db, p, version)
    dw = drawing_adv.build_drawing(tris, meta, spec)
    svg = drawing_adv.drawing_svg(dw)
    return Response(content=svg.encode("utf-8"), media_type="image/svg+xml; charset=utf-8",
                    headers=_cd("%s-工程图-v%d.svg" % (p.name, ver), "drawing-adv-v%d.svg" % ver, download))


@router.get("/projects/{pid}/drawing-adv.dxf")
def drawing_adv_dxf(pid: str, version: int | None = None, download: bool = Query(True), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    spec = _dw_saved_spec(db, p, None)
    ver, tris, meta = _dw_inputs(db, p, version)
    dw = drawing_adv.build_drawing(tris, meta, spec)
    dxf = drawing_adv.drawing_dxf(dw)
    return Response(content=dxf.encode("utf-8"), media_type="application/dxf",
                    headers=_cd("%s-工程图-v%d.dxf" % (p.name, ver), "drawing-adv-v%d.dxf" % ver, download))


@router.get("/projects/{pid}/drawing-adv/preview/{token}.svg")
def drawing_adv_preview_svg(pid: str, token: str, download: bool = Query(False), user: User = Depends(get_current_user),
                            db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "drawing_adv" / (token + ".svg")
    if not f.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    if download:
        return _serve(f, "image/svg+xml", "%s-工程图.svg" % p.name, "drawing-adv.svg", True)
    return FileResponse(str(f), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/projects/{pid}/drawing-adv/preview/{token}.dxf")
def drawing_adv_preview_dxf(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
                            db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "drawing_adv" / (token + ".dxf")
    return _serve(f, "application/dxf", "%s-工程图.dxf" % p.name, "drawing-adv.dxf", download)


def _dxf_preview_pdf(folder, token: str, filename: str, ascii_name: str, download: bool):
    """按需把预览目录里的 <token>.dxf 渲染成 <token>.pdf 并返回（缺 matplotlib/ezdxf 时 503）。"""
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    dxf = folder / (token + ".dxf")
    if not dxf.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    pdf = folder / (token + ".pdf")
    need = True
    try:
        need = (not pdf.is_file()) or pdf.stat().st_mtime < dxf.stat().st_mtime or pdf.stat().st_size <= 500
    except OSError:
        need = True
    if need and not exports.dxf_to_pdf(dxf, pdf):
        raise HTTPException(status_code=503, detail="PDF 渲染不可用（服务端缺少 matplotlib / ezdxf）")
    return _serve(pdf, "application/pdf", filename, ascii_name, download)


@router.get("/projects/{pid}/drawing-adv/preview/{token}.pdf")
def drawing_adv_preview_pdf(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
                            db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    return _dxf_preview_pdf(project_dir(p.id) / "drawing_adv", token, "%s-工程图.pdf" % p.name, "drawing-adv.pdf", download)


# ═══════════════════════════ ⑩-B 单页剖面图（3D → 2D 剖面） ═══════════════════════════

class SectionIn(BaseModel):
    axis: str = "x"
    normal: list[float] | None = None
    pos: float | None = None
    frac: float | None = None
    version: int | None = None
    title: str = ""


def _parse_sec_args(axis: str, normal, pos, frac):
    """校验并归一化剖切参数：返回 (axis, normal_list|None, pos, frac)。"""
    ax = str(axis or "x").lower()
    nrm = normal
    if isinstance(nrm, str):
        parts = [t for t in re.split(r"[,\s]+", nrm.strip()) if t]
        if not parts:
            nrm = None
        else:
            try:
                nrm = [float(t) for t in parts]
            except ValueError:
                raise HTTPException(status_code=400, detail="剖切法向量必须为 3 个数字（如 1,0,0）")
    if nrm is not None:
        try:
            nrm = [float(x) for x in nrm]
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="剖切法向量必须为 3 个数字")
        if len(nrm) != 3:
            raise HTTPException(status_code=400, detail="剖切法向量须包含 3 个分量 (nx, ny, nz)")
        if sum(abs(x) for x in nrm) < 1e-9 or not all(math.isfinite(x) for x in nrm):
            raise HTTPException(status_code=400, detail="剖切法向量不能为零向量")
    elif ax not in ("x", "y", "z"):
        raise HTTPException(status_code=400, detail="剖切方向须为 X / Y / Z（或提供法向量 normal）")
    try:
        pv = None if pos in (None, "") else float(pos)
        fv = None if frac in (None, "") else float(frac)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="剖切位置/比例必须为数字")
    if pv is not None and not math.isfinite(pv):
        raise HTTPException(status_code=400, detail="剖切位置必须为有限数字")
    return ax, nrm, pv, fv


def _sec_data(p: Project, tris, meta: dict, ax: str, nrm, pos, frac, title: str = "") -> dict:
    try:
        return drawing_adv.build_section_only(tris, meta, axis=ax, frac=frac, pos=pos, normal=nrm, title=title or p.name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/projects/{pid}/section")
def section_build(pid: str, data: SectionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ax, nrm, pv, fv = _parse_sec_args(data.axis, data.normal, data.pos, data.frac)
    ver, tris, meta = _dw_inputs(db, p, data.version)
    dw = _sec_data(p, tris, meta, ax, nrm, pv, fv, data.title)
    svg = drawing_adv.section_svg(dw)
    dxf = drawing_adv.section_dxf(dw)
    folder = project_dir(p.id) / "section"
    folder.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    (folder / (tok + ".svg")).write_text(svg, encoding="utf-8")
    (folder / (tok + ".dxf")).write_text(dxf, encoding="utf-8")
    for sfx in (".svg", ".dxf", ".pdf"):
        _cleanup_files(folder, 8, tok, sfx)
    base = "/api/projects/%s/section" % p.id
    sc = dw["section"]
    return {"ok": True, "token": tok, "version": ver, "axis": sc["axis"], "normal": sc["normal"], "pos": sc["pos"],
            "plane": sc["plane"], "plane_label": sc["plane_label"], "range": sc["range"], "ranges": _tris_ranges(tris),
            "area": sc["area"], "closed": sc["closed"], "bounds": sc["bounds"], "segments": len(sc["segments"]),
            "loops": len(sc["loops"]), "hatch": len(sc["hatch"]),
            "svg_url": base + "/preview/" + tok + ".svg", "dxf_url": base + "/preview/" + tok + ".dxf",
            "pdf_url": base + "/preview/" + tok + ".pdf",
            "title": dw["title"], "bbox": dw["bbox"], "bmin": dw["bmin"], "bmax": dw["bmax"], "svg": svg}


@router.get("/projects/{pid}/section.svg")
def section_svg_get(pid: str, axis: str = Query("x"), pos: str | None = Query(None), frac: str | None = Query(None),
                    normal: str | None = Query(None), version: int | None = None, title: str = Query(""),
                    download: bool = Query(False), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ax, nrm, pv, fv = _parse_sec_args(axis, normal, pos, frac)
    ver, tris, meta = _dw_inputs(db, p, version)
    dw = _sec_data(p, tris, meta, ax, nrm, pv, fv, title)
    svg = drawing_adv.section_svg(dw)
    return Response(content=svg.encode("utf-8"), media_type="image/svg+xml; charset=utf-8",
                    headers=_cd("%s-剖面图-v%d.svg" % (p.name, ver), "section-v%d.svg" % ver, download))


@router.get("/projects/{pid}/section.dxf")
def section_dxf_get(pid: str, axis: str = Query("x"), pos: str | None = Query(None), frac: str | None = Query(None),
                    normal: str | None = Query(None), version: int | None = None, title: str = Query(""),
                    download: bool = Query(True), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ax, nrm, pv, fv = _parse_sec_args(axis, normal, pos, frac)
    ver, tris, meta = _dw_inputs(db, p, version)
    dw = _sec_data(p, tris, meta, ax, nrm, pv, fv, title)
    dxf = drawing_adv.section_dxf(dw)
    return Response(content=dxf.encode("utf-8"), media_type="application/dxf",
                    headers=_cd("%s-剖面图-v%d.dxf" % (p.name, ver), "section-v%d.dxf" % ver, download))


@router.get("/projects/{pid}/section/preview/{token}.svg")
def section_preview_svg(pid: str, token: str, download: bool = Query(False), user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "section" / (token + ".svg")
    if not f.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    if download:
        return _serve(f, "image/svg+xml", "%s-剖面图.svg" % p.name, "section.svg", True)
    return FileResponse(str(f), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/projects/{pid}/section/preview/{token}.dxf")
def section_preview_dxf(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "section" / (token + ".dxf")
    return _serve(f, "application/dxf", "%s-剖面图.dxf" % p.name, "section.dxf", download)


@router.get("/projects/{pid}/section/preview/{token}.pdf")
def section_preview_pdf(pid: str, token: str, download: bool = Query(True), user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    return _dxf_preview_pdf(project_dir(p.id) / "section", token, "%s-剖面图.pdf" % p.name, "section.pdf", download)


# ═══════════════════════════ ⑪ 运动仿真 ═══════════════════════════

def _motion_items(db, user, p: Project):
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    src = [dict(it) for it in (cfg.get("items") or []) if it.get("visible", True)]
    items, raw = [], []
    for it in src:
        if not it.get("id"):
            it["id"] = new_id()[:10]
        ref, tris, _vdir = _load_item_tris(db, user, it)
        if not it.get("name"):
            it["name"] = ref.name
        raw.append(tris)
        items.append(it)
    return items, raw


@router.get("/projects/{pid}/assembly/motion")
def motion_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    items = [{"id": it.get("id"), "name": it.get("name") or it.get("ref_name") or "", "color": it.get("color") or "",
              "visible": bool(it.get("visible", True))} for it in (cfg.get("items") or [])]
    vis = [it for it in items if it["visible"]]
    last = get_setting(db, p.id, "motion", {}) or {}
    return {"ok": True, "items": items, "count": len(vis),
            "drivers_rotate": motion.default_drivers(vis, "rotate") if vis else [],
            "drivers_explode": motion.default_drivers(vis, "explode") if vis else [],
            "last": last.get("last") if last else None}


class MotionIn(BaseModel):
    drivers: list[dict] | None = None
    kind: str = "rotate"
    frames: int = 24
    check_every: int = 2
    size: int = 420
    duration: int = 80
    yaw: float = 35.0
    pitch: float = 25.0


@router.post("/projects/{pid}/assembly/motion")
def motion_run(pid: str, data: MotionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    items, raw = _motion_items(db, user, p)
    if len(items) < 1:
        raise HTTPException(status_code=400, detail="装配为空，请先在装配面板添加零件")
    drivers = data.drivers if data.drivers else motion.default_drivers(items, data.kind or "rotate")
    tok = new_id()
    root = _project_tmp(p.id, "motion", tok + ".gif")
    try:
        res = motion.simulate(raw, items, drivers, frames=int(data.frames or 24), check_every=int(data.check_every or 2),
                              size=int(data.size or 420), duration=int(data.duration or 80), yaw=float(data.yaw), pitch=float(data.pitch),
                              out_path=str(root))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)[:200])
    _cleanup_files(root.parent, 6, tok)
    res["token"] = tok
    res["gif_url"] = "/api/projects/%s/motion/%s.gif" % (p.id, tok)
    rec = {"token": tok, "gif_url": res["gif_url"], "drivers": drivers, "has_collision": res.get("has_collision"),
           "collisions": res.get("collisions") or [], "frames": res.get("frames"), "duration_ms": res.get("duration_ms"),
           "gif_kb": res.get("gif_kb"), "created_at": iso(now_utc())}
    set_setting(db, p.id, "motion", {"last": rec})
    return res


@router.get("/projects/{pid}/motion/{token}.gif")
def motion_gif(pid: str, token: str, download: bool = Query(False), user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not _TOK.match(token):
        raise HTTPException(status_code=404, detail="文件不存在")
    f = project_dir(p.id) / "motion" / (token + ".gif")
    if not f.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    if download:
        return _serve(f, "image/gif", "%s-运动仿真.gif" % p.name, "motion-%s.gif" % token, True)
    return FileResponse(str(f), media_type="image/gif", headers={"Cache-Control": "no-store"})


# ═══════════════════════════ ⑫ 钣金成形校核 / 展开 ═══════════════════════════

@router.post("/projects/{pid}/sheet/forming-calc")
def sheet_forming_calc(pid: str, payload: dict = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    pl = payload or {}
    if isinstance(pl.get("payload"), dict) and len(pl) == 1:
        pl = pl["payload"]
    try:
        return sheet_adv.forming_calc(pl)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(status_code=400, detail="成形校核失败：%s" % str(e)[:160])


class UnfoldIn(BaseModel):
    table: dict | None = None


def _resolve_table(db, p: Project, tbl) -> dict:
    if isinstance(tbl, dict) and tbl.get("thickness"):
        return tbl
    s = get_setting(db, p.id, "sheet", None)
    if isinstance(s, dict) and s.get("thickness"):
        return s
    return sheet_adv.table_from_params(p.code or "", params_mod.parse_params(p.code or ""))


@router.post("/projects/{pid}/sheet/unfold")
def sheet_unfold(pid: str, data: UnfoldIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = _resolve_table(db, p, data.table)
    try:
        u = sheet_adv.unfold(tbl)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(status_code=400, detail="展开失败：%s" % str(e)[:160])
    return {"ok": True, "table": tbl, "unfold": u, "svg": sheet_adv.unfold_svg(u, p.name)}


@router.get("/projects/{pid}/sheet/unfold.dxf")
def sheet_unfold_dxf(pid: str, download: bool = Query(True), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = _resolve_table(db, p, None)
    try:
        u = sheet_adv.unfold(tbl)
        content = sheet_adv.unfold_dxf(u)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(status_code=400, detail="展开失败：%s" % str(e)[:160])
    return Response(content=content.encode("utf-8"), media_type="application/dxf",
                    headers=_cd("%s-展开图.dxf" % p.name, "unfold.dxf", download))


@router.get("/projects/{pid}/sheet/unfold.svg")
def sheet_unfold_svg(pid: str, download: bool = Query(False), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = _resolve_table(db, p, None)
    try:
        u = sheet_adv.unfold(tbl)
        content = sheet_adv.unfold_svg(u, p.name)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(status_code=400, detail="展开失败：%s" % str(e)[:160])
    return Response(content=content, media_type="image/svg+xml; charset=utf-8",
                    headers=_cd("%s-展开图.svg" % p.name, "unfold.svg", download))
