# -*- coding: utf-8 -*-
"""扩展路由：参数化重建 / 批量生成 / 对比 / 分析(成本·DFM) / AI 审图与工艺文档 /
项目导入导出 / 只读分享链接与二维码 / API Token / 操作日志 / 用户模板。"""
from __future__ import annotations

import base64
import difflib
import json
import re
import secrets
import shutil
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from .. import config, exports, llm, materials, params as params_mod, templates as tpl_mod, utemplates
from ..categories import CATEGORIES, DEFAULT_CATEGORY, get_category
from ..database import get_db
from ..generation import clean_outputs, run_to_dir, short_error
from ..models import Activity, ApiToken, Message, Project, Share, User, UserTemplate, Version, now_utc
from ..runner import run_code
from ..schemas import (
    AnalysisReviewIn, BatchCreateIn, ImportIn, ParamsApplyIn, ShareCreateIn, TokenCreateIn,
    UserTemplateCreateIn, UserTemplateSaveIn,
)
from ..security import get_current_user, hash_api_token, new_api_token
from ..service import (
    activity_payload, get_owned, iso, load_json, log_activity, next_version, project_detail,
    project_summary, version_dir, version_payload,
)
from .generate import _add_message, _fresh_version_dir, _save_model_version
from .projects import _create_project

router = APIRouter(prefix="/api", tags=["extra"])


# ─────────────────────────────── 通用小工具 ───────────────────────────────

def _ascii_name(name: str, ext: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name or "").strip("_")[:60]
    return (safe or "cadforge") + ext


def _attachment(filename: str, ascii_fallback: str) -> str:
    return "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (ascii_fallback, quote(filename, safe=""))


def _find_version(db: Session, pid: str, version: int) -> Version | None:
    return db.query(Version).filter(Version.project_id == pid, Version.version == int(version)).first()


def _local_stl_info(pid: str, version: int) -> dict | None:
    stl = version_dir(pid, version) / "model.stl"
    if not stl.is_file():
        return None
    try:
        if stl.stat().st_size > 80 * 1024 * 1024:
            return None
        return materials._stl_overhang(str(stl))
    except Exception:  # noqa: BLE001
        return None


# ─────────────────────────────── 材料 / 工艺库 ───────────────────────────────

@router.get("/materials")
def get_materials(user: User = Depends(get_current_user)):
    return {"materials": materials.material_list(), "processes": materials.process_list()}


# ─────────────────────────────── 参数面板 ───────────────────────────────

def _merge_template_schema(db, user, p: Project, schema: list[dict]) -> list[dict]:
    """用模板定义补充/收窄参数的范围、标签、单位。"""
    tid = p.template_id or ""
    if not tid:
        return schema
    extra: dict = {}
    if tid.startswith("ut_"):
        ut = utemplates.get_user_template(db, user, tid)
        if ut is not None:
            extra = {s["name"]: s for s in (load_json(ut.params_schema, []) or [])}
    else:
        tpl = tpl_mod.get_template(tid)
        if tpl:
            for s in tpl["params"]:
                if s["type"] in ("number", "int"):
                    extra[s["name"]] = s
                    extra[s["name"].upper()] = s
    for s in schema:
        t = extra.get(s["name"])
        if not t:
            continue
        if t.get("label"):
            s["label"] = t["label"]
        if t.get("unit") is not None and t.get("unit") != "":
            s["unit"] = t["unit"]
        if t.get("type") == "int":
            s["kind"] = "int"
            s["step"] = 1
        for k in ("min", "max", "step"):
            if t.get(k) is not None:
                try:
                    s[k] = float(t[k]) if s["kind"] != "int" else int(round(float(t[k])))
                except (TypeError, ValueError):
                    pass
    return schema


@router.get("/projects/{pid}/params")
def get_project_params(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    code = p.code or ""
    schema = params_mod.parse_params(code)
    if p.template_id:
        schema = _merge_template_schema(db, user, p, schema)
    return {"project_id": pid, "version": p.current_version or 0, "params": schema,
            "template_id": p.template_id or "", "has_params": bool(schema)}


@router.get("/projects/{pid}/versions/{version}/tree")
def get_version_tree(pid: str, version: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """特征树：优先取 meta 缓存；旧版本没有缓存时重跑脚本追踪生成并写回缓存。"""
    p = get_owned(db, user, pid)
    v = _find_version(db, pid, version)
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    vmeta = load_json(v.meta, {})
    tree = vmeta.get("tree") if isinstance(vmeta, dict) else None
    vd = version_dir(pid, v.version)
    if isinstance(tree, dict) and isinstance(tree.get("root"), dict) and int(tree.get("v") or 0) >= 2:
        # 旧版缓存（无 v2 高亮几何 / 无面边拾取数据）需重算一次；同时确认高亮文件仍在
        hl_n = int(tree.get("hl") or 0)
        hl_ok = hl_n <= 0 or any((vd / "tree").glob("hl_*.stl"))
        if hl_ok and (vd / "pick.bin").is_file():
            return {"version": v.version, "tree": tree, "cached": True}
    code = v.code or p.code or ""
    if not code.strip():
        return {"version": v.version, "tree": None, "cached": False, "error": "该版本没有建模脚本"}
    meta, err = run_code(code, hl_dir=str(vd / "tree"), pick_path=str(vd / "pick.bin"))
    if err:
        return {"version": v.version, "tree": None, "cached": False, "error": short_error(err)}
    tree = meta.get("tree") if isinstance(meta, dict) else None
    if not isinstance(tree, dict) or not isinstance(tree.get("root"), dict):
        return {"version": v.version, "tree": None, "cached": False}
    if not isinstance(vmeta, dict):
        vmeta = {}
    vmeta["tree"] = tree
    v.meta = json.dumps(vmeta, ensure_ascii=False)
    if p.current_version == v.version:
        pmeta = load_json(p.meta, {})
        if not isinstance(pmeta, dict):
            pmeta = {}
        pmeta["tree"] = tree
        p.meta = json.dumps(pmeta, ensure_ascii=False)
    db.commit()
    return {"version": v.version, "tree": tree, "cached": False}


@router.get("/projects/{pid}/versions/{version}/tree/hl/{sid}.stl")
def get_tree_highlight(pid: str, version: int, sid: int, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """特征树节点对应的着色高亮几何（与 model.stl 同一坐标系）。"""
    get_owned(db, user, pid)
    if _find_version(db, pid, version) is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    if sid <= 0 or sid > 100000:
        raise HTTPException(status_code=404, detail="高亮几何不存在")
    path = version_dir(pid, version) / "tree" / ("hl_%d.stl" % sid)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="高亮几何不存在")
    return FileResponse(str(path), media_type="model/stl",
                        headers={"Cache-Control": "private, max-age=0, must-revalidate"})


@router.get("/projects/{pid}/versions/{version}/pick.bin")
def get_version_pick(pid: str, version: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """3D 视区面/边拾取数据（二进制 CFPK，与 model.stl 同一坐标系）。缺失时重跑脚本生成一次。"""
    p = get_owned(db, user, pid)
    v = _find_version(db, pid, version)
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    path = version_dir(pid, v.version) / "pick.bin"
    if not path.is_file():
        code = v.code or p.code or ""
        if code.strip():
            run_code(code, pick_path=str(path))
    if not path.is_file():
        raise HTTPException(status_code=404, detail="拾取数据不存在")
    return FileResponse(str(path), media_type="application/octet-stream",
                        headers={"Cache-Control": "private, max-age=0, must-revalidate"})


@router.post("/projects/{pid}/params")
def apply_project_params(pid: str, data: ParamsApplyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    code = p.code or ""
    schema = _merge_template_schema(db, user, p, params_mod.parse_params(code))
    changes = dict(data.params or {})
    rejected: list[dict] = []
    by_s = {s["name"]: s for s in schema}
    for nm in list(changes.keys()):
        sp = by_s.get(nm)
        if not sp:
            continue
        try:
            val = float(changes[nm])
        except (TypeError, ValueError):
            continue
        import math as _m
        if not _m.isfinite(val) or val < float(sp["min"]) or val > float(sp["max"]):
            rejected.append({"name": nm, "reason": "超出允许范围 %s ~ %s" % (sp["min"], sp["max"])})
            changes.pop(nm, None)
    new_code, applied, rej2 = params_mod.apply_params(code, changes, schema)
    rejected += rej2
    if not applied:
        if rejected:
            reply = "参数未生效：" + "；".join("%s %s" % (r["name"], r["reason"]) for r in rejected[:3])
        else:
            reply = "参数没有变化，模型保持不变。"
        return {"ok": True, "changed": False, "reply": reply, "applied": [], "rejected": rejected,
                "version": None, "project": project_summary(p), "params": schema}
    nv = next_version(db, p)
    out = _fresh_version_dir(db, p, nv)
    meta, err = run_to_dir(new_code, out)
    if err or not meta:
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        raise HTTPException(status_code=400, detail="参数重建失败：%s" % short_error(err))
    by = {s["name"]: s for s in schema}
    new_schema = _merge_template_schema(db, user, p, params_mod.parse_params(new_code))
    nb = {s["name"]: s for s in new_schema}
    parts = []
    for n in applied:
        ov = by[n]["value"]
        nvv = nb.get(n, {}).get("value", ov)
        parts.append("%s %s→%s" % (by[n]["label"], ov, nvv))
    tparams = load_json(p.template_params, {}) or {}
    if p.template_id:
        for n in applied:
            if n in tparams and n in nb:
                tparams[n] = nb[n]["value"]
        p.template_params = json.dumps(tparams, ensure_ascii=False)
    note = (data.note or "").strip()[:120] or ("参数调整：" + "，".join(parts[:6]))
    reply = "已按新参数重建模型（v%d）：%s" % (nv, "，".join(parts[:8]))
    v = _save_model_version(db, p, nv, new_code, meta, note[:300], source="param")
    _add_message(db, pid, "assistant", reply, "model", nv)
    log_activity(db, user, "param", "参数调整：%s（%s，v%d）" % (p.name, note, nv), pid)
    return {"ok": True, "changed": True, "reply": reply, "applied": applied, "rejected": rejected,
            "version": version_payload(pid, v), "project": project_summary(p),
            "params": new_schema, "detail": project_detail(db, p)}


# ─────────────────────────────── 批量生成 ───────────────────────────────

@router.post("/projects/batch")
def batch_create(data: BatchCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = data.items or []
    if not items:
        raise HTTPException(status_code=400, detail="请至少提供一组参数")
    if len(items) > 30:
        raise HTTPException(status_code=400, detail="单次最多批量生成 30 个")
    created: list[dict] = []
    errors: list[dict] = []
    label = ""

    if data.template_id:
        builtin = tpl_mod.get_template(data.template_id)
        ut = None if builtin else utemplates.get_user_template(db, user, data.template_id)
        if builtin is None and ut is None:
            raise HTTPException(status_code=404, detail="模板不存在")
        for i, it in enumerate(items):
            it = it if isinstance(it, dict) else {}
            raw = it.get("params") if isinstance(it.get("params"), dict) else it
            nm = str(it.get("name") or "").strip()[:120]
            try:
                if builtin is not None:
                    code, params, tname, desc = tpl_mod.build_template(builtin["id"], raw)
                    category = builtin["category"]
                    label = label or tname
                    text = "已按参数化模板「%s」批量生成：%s\n参数：%s" % (tname, desc, json.dumps(params, ensure_ascii=False))
                else:
                    code, params, tname, desc, category = utemplates.build_user_template(ut, raw)
                    label = label or tname
                    text = "已按我的模板「%s」批量生成。\n参数：%s" % (tname, json.dumps(params, ensure_ascii=False))
                p = _create_project(db, user, nm or tname, category, code, "模板：" + tname, "template", "template", text,
                                    template_id=data.template_id, template_params=params)
                created.append(project_summary(p))
            except HTTPException as e:
                errors.append({"index": i, "name": nm, "error": str(e.detail)})
            except Exception as e:  # noqa: BLE001
                errors.append({"index": i, "name": nm, "error": short_error(str(e))})
        if created:
            log_activity(db, user, "template", "批量生成 %d 个模型（模板：%s）" % (len(created), label or data.template_id))
        return {"ok": True, "created": created, "errors": errors}

    if data.project_id:
        p = get_owned(db, user, data.project_id)
        schema = params_mod.parse_params(p.code or "")
        for i, it in enumerate(items):
            raw = it.get("params") if isinstance(it, dict) and isinstance(it.get("params"), dict) else (it if isinstance(it, dict) else {})
            try:
                new_code, applied, rejected = params_mod.apply_params(p.code or "", raw, schema)
                if not applied:
                    errors.append({"index": i, "name": it.get("name", "") if isinstance(it, dict) else "",
                                   "error": "参数未变化" if not rejected else "；".join(
                                       "%s %s" % (r["name"], r["reason"]) for r in rejected[:2])})
                    continue
                nv = next_version(db, p)
                out = _fresh_version_dir(db, p, nv)
                meta, err = run_to_dir(new_code, out)
                if err or not meta:
                    clean_outputs(out)
                    shutil.rmtree(out, ignore_errors=True)
                    errors.append({"index": i, "name": it.get("name", "") if isinstance(it, dict) else "",
                                   "error": short_error(err)})
                    continue
                note = "批量参数：" + "，".join(applied[:6])
                v = _save_model_version(db, p, nv, new_code, meta, note[:300], source="param")
                _add_message(db, p.id, "assistant", "批量生成版本 v%d（%s）" % (nv, note), "model", nv)
                created.append({"version": nv, "project": project_summary(p), "applied": applied,
                                "version_payload": version_payload(p.id, v)})
                schema = params_mod.parse_params(new_code)
            except HTTPException as e:
                errors.append({"index": i, "name": it.get("name", "") if isinstance(it, dict) else "", "error": str(e.detail)})
            except Exception as e:  # noqa: BLE001
                errors.append({"index": i, "name": it.get("name", "") if isinstance(it, dict) else "", "error": short_error(str(e))})
        if created:
            log_activity(db, user, "param", "批量生成 %d 个版本：%s" % (len(created), p.name), p.id)
        return {"ok": True, "created": created, "errors": errors, "project": project_summary(p)}

    raise HTTPException(status_code=400, detail="请指定 template_id 或 project_id")


# ─────────────────────────────── 我的模板 ───────────────────────────────

def _save_user_template(db, user, name, category, description, code, source_text: str = ""):
    code = (code or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="脚本为空，无法保存为模板")
    schema = utemplates.schema_for_code(code)
    if not schema:
        raise HTTPException(status_code=400, detail="脚本中没有可识别的顶层数字常量（如 L = 120.0  # 长），无法保存为参数化模板")
    ut = UserTemplate(user_id=user.id, name=(name or "").strip()[:120] or "我的模板",
                      category=category if category in CATEGORIES else "general",
                      description=(description or "").strip()[:600], code=code,
                      params_schema=json.dumps(schema, ensure_ascii=False))
    db.add(ut)
    db.commit()
    db.refresh(ut)
    log_activity(db, user, "template", "保存我的模板「%s」（%d 个参数）%s" % (ut.name, len(schema), ("：" + source_text) if source_text else ""))
    return ut


@router.post("/projects/{pid}/save-template")
def save_project_as_template(pid: str, data: UserTemplateSaveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ut = _save_user_template(db, user, data.name or p.name, p.category, data.description or p.description,
                             p.code or "", "来自项目 %s" % p.name)
    return {"ok": True, "template": utemplates.user_template_payload(ut)}


@router.get("/user-templates")
def list_user_templates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(UserTemplate).filter(UserTemplate.user_id == user.id).order_by(UserTemplate.created_at.desc()).all()
    return {"templates": [utemplates.user_template_payload(u) for u in rows]}


@router.post("/user-templates")
def create_user_template(data: UserTemplateCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    code = data.code
    category = data.category
    desc = data.description
    if data.project_id:
        p = get_owned(db, user, data.project_id)
        code = code or p.code or ""
        category = category or p.category
        desc = desc or p.description or ""
    ut = _save_user_template(db, user, data.name, category or "general", desc, code)
    return {"ok": True, "template": utemplates.user_template_payload(ut)}


@router.delete("/user-templates/{tid}")
def delete_user_template(tid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ut = utemplates.get_user_template(db, user, tid)
    if ut is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    name = ut.name
    db.delete(ut)
    db.commit()
    log_activity(db, user, "template", "删除我的模板「%s」" % name)
    return {"ok": True}


# ─────────────────────────────── 版本对比 ───────────────────────────────

def _cyl_groups(meta: dict) -> dict:
    g: dict = {}
    for c in meta.get("cyl") or []:
        try:
            d = round(float(c.get("d") or 0), 1)
        except (TypeError, ValueError):
            d = 0.0
        k = (str(c.get("kind") or "cyl"), d, bool(c.get("through")))
        g[k] = g.get(k, 0) + 1
    return g


def _cyl_payload(k, n):
    kind, d, through = k
    zh = {"hole": "孔", "boss": "凸台", "shaft": "轴/柱"}.get(kind, "圆柱")
    return {"kind": kind, "label": zh, "d": d, "through": through, "count": n,
            "text": "%s Ø%s%s" % (zh, d, "（通）" if through and kind == "hole" else "")}


@router.get("/projects/{pid}/compare")
def compare_versions(pid: str, a: int | None = None, b: int | None = None,
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    allv = db.query(Version).filter(Version.project_id == pid).order_by(Version.version.asc()).all()
    if not allv:
        raise HTTPException(status_code=404, detail="项目没有版本")
    nums = [v.version for v in allv]
    if b is None:
        b = p.current_version if p.current_version in nums else nums[-1]
    if a is None:
        prev = [n for n in nums if n < b]
        a = prev[-1] if prev else (nums[0] if nums[0] != b else b)
    va, vb = _find_version(db, pid, a), _find_version(db, pid, b)
    if va is None or vb is None:
        raise HTTPException(status_code=404, detail="对比的版本不存在")
    ma, mb = load_json(va.meta, {}) or {}, load_json(vb.meta, {}) or {}

    def _num(d, key, idx=None):
        v = d.get(key)
        if idx is not None:
            if isinstance(v, (list, tuple)) and len(v) > idx:
                v = v[idx]
            else:
                v = None
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    def _holes(m):
        return sum(1 for c in (m.get("cyl") or []) if c.get("kind") == "hole")

    specs = [
        ("bbox_x", "外形长 X", "mm", _num(ma, "bbox", 0), _num(mb, "bbox", 0)),
        ("bbox_y", "外形宽 Y", "mm", _num(ma, "bbox", 1), _num(mb, "bbox", 1)),
        ("bbox_z", "外形高 Z", "mm", _num(ma, "bbox", 2), _num(mb, "bbox", 2)),
        ("volume", "体积", "cm³", (_num(ma, "volume") or 0) / 1000.0 if ma.get("volume") is not None else None,
         (_num(mb, "volume") or 0) / 1000.0 if mb.get("volume") is not None else None),
        ("area", "表面积", "cm²", (_num(ma, "area") or 0) / 100.0 if ma.get("area") is not None else None,
         (_num(mb, "area") or 0) / 100.0 if mb.get("area") is not None else None),
        ("holes", "孔数量", "个", float(_holes(ma)), float(_holes(mb))),
        ("solids", "实体数", "个", float(ma.get("solids") or 1), float(mb.get("solids") or 1)),
    ]
    rows = []
    for key, label, unit, x, y in specs:
        if x is None and y is None:
            continue
        xr = round(x, 2) if x is not None else None
        yr = round(y, 2) if y is not None else None
        delta = round((y - x), 2) if (x is not None and y is not None) else None
        pct = round((y - x) / abs(x) * 100.0, 1) if (x not in (None, 0) and y is not None) else None
        changed = (x is None) != (y is None) or (delta is not None and abs(delta) > 1e-6)
        rows.append({"key": key, "label": label, "unit": unit, "a": xr, "b": yr, "delta": delta, "pct": pct,
                     "changed": bool(changed)})

    ga, gb = _cyl_groups(ma), _cyl_groups(mb)
    added = [_cyl_payload(k, n) for k, n in gb.items() if k not in ga]
    removed = [_cyl_payload(k, n) for k, n in ga.items() if k not in gb]
    qty = []
    for k in gb:
        if k in ga and ga[k] != gb[k]:
            qty.append({"key": "%s|%s|%s" % (k[0], k[1], k[2]), "label": _cyl_payload(k, 0)["text"],
                        "a": ga[k], "b": gb[k], "delta": gb[k] - ga[k]})

    diff_lines: list[str] = []
    truncated = False
    if (va.code or "") != (vb.code or ""):
        for ln in difflib.unified_diff((va.code or "").splitlines(), (vb.code or "").splitlines(),
                                       fromfile="v%d" % va.version, tofile="v%d" % vb.version, lineterm="", n=2):
            diff_lines.append(ln)
            if len(diff_lines) >= 600:
                truncated = True
                break
    return {
        "a": {"version": va.version, "note": va.note or "", "source": va.source or "", "created_at": iso(va.created_at), "meta": ma},
        "b": {"version": vb.version, "note": vb.note or "", "source": vb.source or "", "created_at": iso(vb.created_at), "meta": mb},
        "rows": rows,
        "cyl": {"added": added, "removed": removed, "qty": qty, "count_a": sum(ga.values()), "count_b": sum(gb.values())},
        "diff": diff_lines,
        "diff_truncated": truncated,
        "code_changed": (va.code or "") != (vb.code or ""),
        "versions": nums,
    }


# ─────────────────────────────── 分析：成本 / 材料 / DFM ───────────────────────────────

def _analysis_payload(db, user, p: Project, version: int | None, material: str | None, process: str | None,
                      infill: int = 25, batch: int = 1000) -> dict:
    ver_no = int(version or p.current_version or 0)
    v = _find_version(db, p.id, ver_no)
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    meta = load_json(v.meta, {}) or {}
    code = v.code or ""
    spec = load_json(v.spec, {}) or {}
    if not spec:
        spec = load_json(p.spec, {}) or {}
    stl_info = _local_stl_info(p.id, v.version)
    schema = params_mod.parse_params(code)
    est = materials.estimate(meta, material, process, p.category, infill, batch, stl_info)
    dfm = materials.dfm_checks(meta, code, p.category, spec, stl_info,
                               (est.get("material") or {}).get("key"), (est.get("process") or {}).get("key"), schema)
    counts = {"error": 0, "warn": 0, "info": 0, "ok": 0}
    for c in dfm:
        lv = c.get("level") or "info"
        counts[lv] = counts.get(lv, 0) + 1
    score = max(0, 100 - counts["error"] * 35 - counts["warn"] * 10 - counts["info"] * 2)
    return {"project_id": p.id, "version": v.version, "note": v.note or "", "meta": meta, "schema": schema, "spec": spec,
            "estimate": est, "dfm": dfm, "counts": counts, "score": score,
            "materials": materials.material_list(), "processes": materials.process_list()}


@router.get("/projects/{pid}/analysis")
def project_analysis(pid: str, version: int | None = None, material: str | None = None, process: str | None = None,
                     infill: int = 25, batch: int = 1000,
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    infill = int(min(max(int(infill), 5), 100))
    batch = int(min(max(int(batch), 1), 1000000))
    out = _analysis_payload(db, user, p, version, material, process, infill, batch)
    out["project"] = project_summary(p)
    return out


# ─────────────────────────────── AI 审图 / 工艺文档 ───────────────────────────────

_LV_ICON = {"error": "🔴", "warn": "🟠", "info": "🔵", "ok": "🟢"}
_LV_ZH = {"error": "严重", "warn": "警告", "info": "提示", "ok": "通过"}


def _fmt_money(x) -> str:
    try:
        return ("%.2f" % float(x)).rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "-"


def _summary_brief(p: Project, a: dict) -> str:
    meta, est, counts = a["meta"], a["estimate"], a["counts"]
    mat, proc = est["material"], est["process"]
    bbox = meta.get("bbox") or [0, 0, 0]
    cost = est["cost"]
    cost_txt = "%s 元/件" % _fmt_money(cost.get("total"))
    if proc["key"] == "injection":
        cost_txt += "（含模具 %s 元，批量 %s 件）" % (_fmt_money(cost.get("mold")), cost.get("batch"))
    stl = est.get("stl") or {}
    over = stl.get("overhang_ratio")
    return (
        "项目：%s（%s，v%d）\n"
        "外形：%s × %s × %s mm\n体积：%s cm³；估算质量：%s g；表面积：%s cm²\n"
        "材料：%s；工艺：%s；估算成本：%s；估算工时：%s 分钟\n"
        "悬垂比例：%s；DFM 评分：%d（错误 %d / 警告 %d / 提示 %d）\n"
        "DFM 问题：\n%s\n"
        "脚本常量参数：%s"
    ) % (
        p.name, get_category(p.category)["name"], a["version"],
        _fmt_money(bbox[0]), _fmt_money(bbox[1]), _fmt_money(bbox[2]),
        est["volume_cm3"], est["mass_g"], est["area_cm2"],
        mat["name"], proc["name"], cost_txt, est["time_min"],
        ("%.0f%%" % (over * 100)) if isinstance(over, (int, float)) else "未知",
        a["score"], counts["error"], counts["warn"], counts["info"],
        "\n".join("- [%s] %s：%s" % (_LV_ZH.get(c["level"], ""), c["title"], c["detail"]) for c in a["dfm"]
                  if c["level"] in ("error", "warn", "info")) or "- 无",
        "，".join("%s=%s" % (s["name"], s["value"]) for s in a["schema"][:24]) or "无",
    )


def _local_review(p: Project, a: dict, why: str = "") -> str:
    meta, est, counts, dfm, schema = a["meta"], a["estimate"], a["counts"], a["dfm"], a["schema"]
    mat, proc = est["material"], est["process"]
    bbox = meta.get("bbox") or [0, 0, 0]
    cost = est["cost"]
    lines = ["# 审图 / DFM 报告（本地规则版）", ""]
    if why:
        lines += ["> %s，当前报告由内置规则引擎生成；配置 AI 接口后可获得更深入的语义审图。" % why, ""]
    lines += [
        "## 一、总体结论", "",
        "- **DFM 评分：%d / 100** — 错误 %d 项、警告 %d 项、提示 %d 项、通过 %d 项。" % (
            a["score"], counts["error"], counts["warn"], counts["info"], counts["ok"]),
    ]
    if counts["error"]:
        lines.append("- 存在 **严重问题**，当前模型不建议直接投产，请先处理下列红色项。")
    elif counts["warn"]:
        lines.append("- 无阻断性问题，但有 %d 项警告建议优化后再投产。" % counts["warn"])
    else:
        lines.append("- 未发现明显可制造性问题，可按当前方案打样验证。")
    lines += [
        "", "## 二、项目概况", "",
        "| 项目 | 内容 |", "| --- | --- |",
        "| 项目名称 | %s |" % p.name,
        "| 类别 | %s |" % get_category(p.category)["name"],
        "| 版本 | v%d（%s） |" % (a["version"], a.get("note") or "当前版本"),
        "| 外形尺寸 | %.1f × %.1f × %.1f mm |" % (bbox[0], bbox[1], bbox[2]),
        "| 体积 / 表面积 | %.2f cm³ / %.1f cm² |" % (est["volume_cm3"], est["area_cm2"]),
        "| 材料 | %s（密度 %.2f g/cm³） |" % (mat["name"], mat["density"]),
        "| 工艺 | %s |" % proc["name"],
        "| 估算质量 | %.1f g |" % est["mass_g"],
        "| 估算成本 | %s 元 |" % _fmt_money(cost.get("total")),
        "", "## 三、检查明细", "",
    ]
    for lv in ("error", "warn", "info", "ok"):
        items = [c for c in dfm if c["level"] == lv]
        if not items:
            continue
        lines.append("### %s %s（%d）" % (_LV_ICON[lv], _LV_ZH[lv], len(items)))
        lines.append("")
        for c in items:
            lines.append("- **%s**：%s" % (c["title"], c["detail"]))
        lines.append("")
    lines += ["## 四、优化建议", ""]
    tips: list[str] = []
    for c in dfm:
        t = c["title"]
        if c["level"] == "error":
            tips.append("必须修复「%s」：%s" % (t, c["detail"]))
        elif c["level"] == "warn":
            if "非水密" in t:
                tips.append("检查布尔运算是否完全贯穿/合并，保证实体水密后再导出 3MF 或送去打印。")
            elif "悬垂" in t:
                tips.append("将大平面倾斜 45° 摆放或增加倒角/支撑筋，减少 FDM 支撑与后处理。")
            elif "细长" in t:
                tips.append("细长件建议增加加强筋、加大截面或改为分体拼接，避免翘曲变形。")
            elif "深孔" in t:
                tips.append("深孔改用阶梯钻或放电加工，或把孔深控制在 10× 孔径以内。")
            elif "过小孔" in t:
                tips.append("过小孔适当放大到 ≥1.2 mm（FDM）/ ≥0.6 mm（SLA），或改为打印后钻孔。")
            elif "多实体" in t:
                tips.append("多实体说明零件重叠或分离，建议分别合并为单一实体后再导出。")
            else:
                tips.append("关注「%s」：%s" % (t, c["detail"]))
        elif "螺纹" in t:
            tips.append("螺纹孔建议改为热熔铜螺母或预留 0.2~0.3 mm 间隙，攻丝更可靠。")
        elif "拔模" in t:
            tips.append("注塑件侧面增加 1°~2° 拔模斜度，避免拉伤与顶白。")
    # 依据工艺补充通用建议
    if proc["key"] == "fdm":
        tips.append("FDM 打印建议：层高 0.2 mm、外壁 3 圈、填充 %d%%，热床底面尽量平整。" % est["infill"])
    elif proc["key"] == "injection":
        tips.append("注塑件注意壁厚均匀（避免缩痕），合理设置浇口位置并确认脱模方向。")
    elif proc["key"] == "sheet":
        tips.append("钣金件注意折弯半径 ≥ 板厚，孔到折弯线距离 ≥ 2.5×板厚，避免折裂。")
    elif proc["key"] == "cnc":
        tips.append("CNC 件尽量统一内圆角半径（R ≥ 刀具半径），减少换刀与清角。")
    if not tips:
        tips.append("当前方案未发现明显问题，可直接进入打样/试产阶段。")
    for t in dict.fromkeys(tips):
        lines.append("- " + t)
    lines += ["", "## 五、关键参数", ""]
    if schema:
        lines += ["| 参数 | 说明 | 当前值 | 范围 |", "| --- | --- | --- | --- |"]
        for s in schema[:30]:
            lines.append("| %s | %s | %s %s | %s ~ %s |" % (
                s["name"], s["label"], s["value"], s.get("unit") or "", s["min"], s["max"]))
    else:
        lines.append("（脚本中未识别到顶层参数常量）")
    lines += ["", "---", "", "*本报告由 Owl-cad 内置 DFM 规则引擎生成，估算与建议仅供参考，正式投产前请由工艺工程师复核。*"]
    return "\n".join(lines)


def _local_process_doc(p: Project, a: dict, why: str = "") -> str:
    meta, est, dfm, schema = a["meta"], a["estimate"], a["dfm"], a["schema"]
    mat, proc, cost = est["material"], est["process"], est["cost"]
    bbox = meta.get("bbox") or [0, 0, 0]
    stl = est.get("stl") or {}
    over = stl.get("overhang_ratio")
    key = proc["key"]
    lines = ["# 生产工艺文档", ""]
    if why:
        lines += ["> %s，本文档由内置工艺规则引擎生成。" % why, ""]
    lines += [
        "## 1. 零件概述", "",
        "- 项目名称：%s（%s）" % (p.name, get_category(p.category)["name"]),
        "- 版本：v%d" % a["version"],
        "- 外形尺寸：%.1f × %.1f × %.1f mm" % (bbox[0], bbox[1], bbox[2]),
        "- 体积：%.2f cm³，表面积：%.1f cm²" % (est["volume_cm3"], est["area_cm2"]),
        "- 估算成品质量：%.1f g" % est["mass_g"],
        "", "## 2. 材料与工艺", "",
        "| 项目 | 内容 |", "| --- | --- |",
        "| 推荐材料 | %s（%s） |" % (mat["name"], mat.get("note") or mat.get("group") or ""),
        "| 密度 | %.2f g/cm³ |" % mat["density"],
        "| 材料单价 | %s 元/kg |" % _fmt_money(mat["price"]),
        "| 成型工艺 | %s |" % proc["name"],
        "| 适用材料工艺 | %s |" % "、".join(materials.PROC_BY_KEY[k]["name"] for k in mat["processes"] if k in materials.PROC_BY_KEY),
        "", "## 3. 成本估算", "",
        "| 项目 | 金额 / 数值 |", "| --- | --- |",
        "| 材料费 | %s 元 |" % _fmt_money(cost.get("material")),
        "| 加工费 | %s 元 |" % _fmt_money(cost.get("process")),
    ]
    if key == "injection":
        lines += ["| 模具费 | %s 元（%s 件分摊） |" % (_fmt_money(cost.get("mold")), cost.get("batch")),
                  "| 单件成本 | %s 元 |" % _fmt_money(cost.get("unit")),
                  "| 批量总价 | %s 元 |" % _fmt_money(cost.get("total_batch"))]
    else:
        lines += ["| 单件总价 | %s 元 |" % _fmt_money(cost.get("total")),
                  "| 估算工时 | %.1f 分钟 |" % est["time_min"]]
    lines.append("")
    for n in est.get("notes") or []:
        lines.append("- " + n)
    lines += ["", "## 4. 工艺参数建议", ""]
    if key == "fdm":
        lines += [
            "- 打印方式：FDM 熔融沉积，推荐喷嘴 0.4 mm，层高 0.2 mm（精细件 0.12 mm）",
            "- 壁厚：外壁 3 圈（约 1.2 mm），顶/底层 ≥ 4 层",
            "- 填充率：%d%%（由分析面板设置）" % est["infill"],
            "- 摆放：以底面贴热床，尽量减少支撑；%s" % (
                ("当前悬垂比例约 %.0f%%，超出 12%% 的部分建议添加支撑或优化摆放。" % (over * 100)) if isinstance(over, (int, float)) else "注意悬垂面。"),
            "- 后处理：去除支撑、打磨毛刺，螺纹孔可攻丝或热熔铜螺母（预留 0.2~0.3 mm 间隙）",
            "- 公差参考：一般 ±0.3 mm 或 ±0.5%%（取大者）",
        ]
    elif key == "sla":
        lines += [
            "- 打印方式：SLA / LCD 光固化，层厚 0.05~0.1 mm",
            "- 摆放：重要外观面避免朝向支撑面，悬垂角 < 45° 需加支撑",
            "- 后处理：异丙醇清洗 5~10 分钟、二次固化，去除支撑后打磨",
            "- 公差参考：±0.2 mm",
        ]
    elif key == "cnc":
        lines += [
            "- 毛坯：%s，单边留 3 mm 余量（参考毛坯约 %.0f×%.0f×%.0f mm）" % (
                mat["name"], bbox[0] + 6, bbox[1] + 6, bbox[2] + 6),
            "- 工序：粗铣（Ø10 立铣，留 0.3 mm 余量）→ 精铣（Ø6/Ø4）→ 钻/铰孔 → 去毛刺",
            "- 装夹：平口钳或真空吸盘，注意基准面与工艺凸台",
            "- 内圆角半径建议 ≥ 刀具半径（R3 或 R5），深腔注意刀具悬伸",
            "- 表面处理：%s" % ("本色阳极氧化 / 喷砂" if mat["key"].startswith("al") else ("本色钝化 / 拉丝" if mat["key"].startswith("ss") else "发黑 / 防锈油")),
            "- 公差参考：一般尺寸 ±0.05~0.1 mm，孔距 ±0.05 mm",
        ]
    elif key == "injection":
        lines += [
            "- 模具：按投影面积估算模具费 %s 元，建议批量 ≥ %s 件" % (_fmt_money(cost.get("mold")), cost.get("batch")),
            "- 拔模：侧面 1°~2°，外观面抛光；分型面选择在最大轮廓处",
            "- 壁厚：尽量均匀（1.5~2.5 mm），转角加 R ≥ 0.5×壁厚，避免缩痕",
            "- 浇口：优先从非外观面或隐藏处进胶，必要时增加冷料井/排气槽",
            "- 收缩：按材料缩水率放大模具型腔（%s 约 0.4%%~0.6%%）" % mat["name"],
            "- 批量试模：先做 T1 样件确认尺寸与外观",
        ]
    elif key == "sheet":
        t = est.get("extra", {}).get("thickness")
        lines += [
            "- 下料：激光切割 / 等离子切割，按展开图排版（含 15% 损耗）",
            "- 折弯：折弯半径 ≥ 板厚（参考板厚 %s mm），孔到折弯线距离 ≥ 2.5×板厚" % (t if t else "-"),
            "- 工序：下料 → 去毛刺 → 折弯 → 焊接/铆接 → 表面处理",
            "- 表面处理：%s" % ("喷砂 / 阳极氧化" if mat["key"].startswith("al") else ("喷塑 / 电镀" if mat["key"] == "q235" else "抛光 / 钝化")),
            "- 公差参考：±0.2 mm（激光），折弯角度 ±0.5°",
        ]
    elif key == "turning":
        lines += [
            "- 设备：数控车床，棒料 Ø%.0f×%.0f mm" % (max(bbox[0], bbox[1]) + 4, bbox[2] + 4),
            "- 工序：粗车 → 精车 → 钻孔/攻丝 → 切断 → 去毛刺",
            "- 切削：粗车转速约 1200 rpm / 进给 0.15 mm/r；精车 2000 rpm / 0.05 mm/r",
            "- 表面粗糙度：Ra 1.6~3.2 μm",
            "- 公差参考：外圆 h7~h9，长度 ±0.1 mm",
        ]
    lines += ["", "## 5. 质量检验", ""]
    checks = ["外观：无裂纹、缺料、飞边、明显划伤（外观面按 GB/T 2828.1 II 级 AQL 1.0 抽检）",
              "尺寸：关键尺寸（配合面、孔距、外形）按图纸全检或首件检验",
              "装配：与配合零件试装，活动件动作顺畅无卡滞"]
    if key in ("fdm", "sla"):
        checks.append("强度：承力件可做跌落 / 承重测试，填充率不足时适当提高")
    if key in ("cnc", "turning", "injection"):
        checks.append("材料证明：核对材质单 / 牌号，必要时做光谱分析")
    lines += ["- " + c for c in checks]
    lines += ["", "## 6. 包装与交付", "",
              "- 单件气泡袋独立包装，按批次装箱并贴标识（项目名 / 版本 / 数量 / 日期）",
              "- 随货交付：3D 模型（STL/STEP/3MF）、2D 工程图（PDF/DXF）、BOM 清单",
              "- 版本号：v%d；设计变更需更新版本并重新确认工艺" % a["version"], ""]
    if schema:
        lines += ["## 7. 关键设计参数", "", "| 参数 | 说明 | 数值 |", "| --- | --- | --- |"]
        for s in schema[:30]:
            lines.append("| %s | %s | %s %s |" % (s["name"], s["label"], s["value"], s.get("unit") or ""))
        lines.append("")
    lines += ["---", "", "*本文档由 Owl-cad 根据模型数据与经验公式自动生成，实际工艺参数以试产验证为准。*"]
    return "\n".join(lines)


def _ai_markdown(system: str, user_text: str, keys=("markdown", "report", "content", "document", "text")) -> tuple[str | None, str]:
    """调用 LLM 返回 markdown；失败返回 (None, 原因)。"""
    try:
        obj = llm.llm_call([{"role": "system", "content": system}, {"role": "user", "content": user_text}], max_tokens=3000)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "未配置" in msg:
            return None, "AI 接口未配置"
        return None, "AI 调用失败（%s）" % msg[:80]
    for k in keys:
        v = obj.get(k)
        if isinstance(v, str) and len(v.strip()) > 30:
            return v.strip(), ""
    return None, "AI 返回内容为空"


def _review_or_doc(db, user, p: Project, data: AnalysisReviewIn, kind: str) -> dict:
    a = _analysis_payload(db, user, p, data.version, data.material, data.process, data.infill, data.batch)
    brief = _summary_brief(p, a)
    if kind == "review":
        system = ("你是一名资深机械/结构工艺工程师（DFM 专家）。根据给定的模型数据，输出一份中文 Markdown 审图报告，"
                  "必须包含：总体结论、结构/尺寸检查、可制造性问题（按严重程度分级）、具体可执行的优化建议、风险清单。"
                  "只输出 JSON 对象：{\"markdown\": \"完整的 Markdown 文本\"}，不要输出任何其他文字。")
        user_text = "请为下面的零件出具 DFM 审图报告：\n" + brief
        md, why = _ai_markdown(system, user_text)
        if md:
            return {"markdown": md, "ai": True, "note": "由 AI 生成", "version": a["version"], "score": a["score"], "counts": a["counts"]}
        return {"markdown": _local_review(p, a, why), "ai": False, "note": why + "，已使用本地规则报告", "version": a["version"], "score": a["score"], "counts": a["counts"]}
    system = ("你是一名资深制造工艺工程师。根据给定的零件数据，输出一份中文 Markdown 生产工艺文档，"
              "必须包含：零件概述、材料与工艺、成本估算、工艺参数建议、质量检验要求、包装与交付。"
              "只输出 JSON 对象：{\"markdown\": \"完整的 Markdown 文本\"}，不要输出任何其他文字。")
    user_text = "请为下面的零件编写生产工艺文档：\n" + brief
    md, why = _ai_markdown(system, user_text)
    if md:
        return {"markdown": md, "ai": True, "note": "由 AI 生成", "version": a["version"], "score": a["score"], "counts": a["counts"]}
    return {"markdown": _local_process_doc(p, a, why), "ai": False, "note": why + "，已使用本地工艺文档", "version": a["version"], "score": a["score"], "counts": a["counts"]}


@router.post("/projects/{pid}/review")
def project_review(pid: str, data: AnalysisReviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    out = _review_or_doc(db, user, p, data, "review")
    log_activity(db, user, "review", "AI 审图：%s（v%d，%s）" % (p.name, out["version"], "AI" if out["ai"] else "本地规则"), pid)
    return out


@router.post("/projects/{pid}/process-doc")
def project_process_doc(pid: str, data: AnalysisReviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    out = _review_or_doc(db, user, p, data, "process")
    log_activity(db, user, "process", "生成工艺文档：%s（v%d，%s）" % (p.name, out["version"], "AI" if out["ai"] else "本地规则"), pid)
    return out


# ─────────────────────────────── 项目备份导出 / 导入 ───────────────────────────────

@router.get("/projects/{pid}/export")
def export_project(pid: str, download: int = 0, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    data = exports.export_project_json(db, p)
    log_activity(db, user, "export", "导出项目备份：%s（%d 个版本）" % (p.name, len(data.get("history") or [])), pid)
    if download:
        headers = {"Content-Disposition": _attachment("%s.cadforge.json" % (p.name or "project"), _ascii_name(p.name, ".cadforge.json"))}
        return Response(content=json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json; charset=utf-8", headers=headers)
    return data


@router.post("/projects/import")
def import_project(data: ImportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    obj = data.data
    if obj is None:
        raw_b64 = (data.data_b64 or "").strip()
        if raw_b64.startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[-1]
        if not raw_b64:
            raise HTTPException(status_code=400, detail="请提供备份文件内容")
        try:
            raw = base64.b64decode(raw_b64, validate=False)
        except Exception:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="备份文件不是合法的 Base64 数据")
        if len(raw) > 20 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="备份文件过大（上限 20 MB）")
        try:
            obj = json.loads(raw.decode("utf-8-sig"))
        except Exception:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="备份文件不是合法的 JSON")
    if not isinstance(obj, dict) or obj.get("format") != "cadforge-project":
        raise HTTPException(status_code=400, detail="不是 Owl-cad 项目备份文件（format 应为 cadforge-project）")

    name = str(obj.get("name") or "").strip()[:120] or "导入的项目"
    category = obj.get("category") if obj.get("category") in CATEGORIES else DEFAULT_CATEGORY
    description = str(obj.get("description") or "")[:4000]
    hist_raw = obj.get("history") if isinstance(obj.get("history"), list) else []
    hist: list[dict] = []
    for h in hist_raw:
        if isinstance(h, dict) and isinstance(h.get("code"), str) and h["code"].strip():
            hist.append(h)
    hist = hist[-12:]
    code_now = obj.get("code") if isinstance(obj.get("code"), str) and obj["code"].strip() else ""
    if code_now and (not hist or (hist[-1].get("code") or "").strip() != code_now.strip()):
        hist.append({"note": "备份中的当前版本", "source": "import", "code": code_now, "spec": obj.get("spec") or {}})
    if not hist:
        raise HTTPException(status_code=400, detail="备份文件中没有可用的脚本代码，无法恢复")

    first = hist[0]
    try:
        p = _create_project(db, user, name, category, first["code"], "导入备份：%s" % (str(first.get("note") or "")[:120] or "初始版本"),
                            "import", "model", "已从备份文件导入项目「%s」（共 %d 个历史版本）。" % (name, len(hist)),
                            template_id=str(obj.get("template_id") or "")[:64], template_params=obj.get("template_params") or {},
                            description=description)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="导入失败：%s" % short_error(str(e)))

    errors: list[str] = []
    v1 = _find_version(db, p.id, 1)
    if v1 is not None:
        try:
            v1.spec = json.dumps(first.get("spec") or {}, ensure_ascii=False)
            db.add(v1)
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        if not p.spec or p.spec == "{}":
            try:
                p.spec = v1.spec or "{}"
                db.add(p)
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
    imported = 1
    for idx, h in enumerate(hist[1:], start=2):
        code = h["code"]
        nv = next_version(db, p)
        out = _fresh_version_dir(db, p, nv)
        meta, err = run_to_dir(code, out)
        if err or not meta:
            clean_outputs(out)
            shutil.rmtree(out, ignore_errors=True)
            errors.append("历史版本 #%d 重建失败：%s" % (idx, short_error(err)))
            continue
        note = str(h.get("note") or ("导入的 v%d" % idx))[:300]
        src = str(h.get("source") or "import")[:32]
        try:
            _save_model_version(db, p, nv, code, meta, note, source=src, spec=json.dumps(h.get("spec") or {}, ensure_ascii=False))
            imported += 1
        except Exception as e:  # noqa: BLE001
            db.rollback()
            errors.append("历史版本 #%d 保存失败：%s" % (idx, short_error(str(e))))
    _add_message(db, p.id, "assistant", "导入完成：成功恢复 %d 个版本%s。" % (
        imported, ("，" + str(len(errors)) + " 个失败") if errors else ""), "text")
    log_activity(db, user, "import", "导入项目备份：%s（%d 个版本）" % (p.name, imported), p.id)
    db.refresh(p)
    return {"ok": True, "project": project_detail(db, p), "imported_versions": imported, "errors": errors}


# ─────────────────────────────── 只读分享链接 ───────────────────────────────

def _base_url(request: Request) -> str:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc or "").split(",")[0].strip()
    return "%s://%s" % (proto, host)


def _is_expired(sh: Share) -> bool:
    if not sh.expires_at:
        return False
    exp = sh.expires_at
    if exp.tzinfo is None:
        from datetime import timezone as _tz
        exp = exp.replace(tzinfo=_tz.utc)
    return exp <= now_utc()


def _share_payload(request: Request, sh: Share, p: Project | None = None) -> dict:
    base = _base_url(request)
    path = "/s/" + sh.token
    expired = _is_expired(sh)
    return {
        "id": sh.id, "token": sh.token, "path": path, "url": base + path,
        "title": sh.title or (p.name if p else ""),
        "project_id": sh.project_id, "project_name": p.name if p else "",
        "version": sh.version, "created_at": iso(sh.created_at),
        "expires_at": iso(sh.expires_at) if sh.expires_at else None,
        "expired": expired, "revoked": bool(sh.revoked), "views": int(sh.views or 0),
        "active": (not sh.revoked) and (not expired),
    }


def _own_share(db, user, sid: int) -> Share:
    sh = db.get(Share, sid)
    if sh is None or sh.user_id != user.id:
        raise HTTPException(status_code=404, detail="分享不存在")
    return sh


@router.post("/projects/{pid}/shares")
def create_share(pid: str, data: ShareCreateIn, request: Request,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver_no = int(data.version or p.current_version or 0)
    v = _find_version(db, pid, ver_no)
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    token = secrets.token_urlsafe(18)
    for _ in range(5):
        if not db.query(Share).filter(Share.token == token).first():
            break
        token = secrets.token_urlsafe(18)
    expires_at = (now_utc() + timedelta(days=int(data.expires_days))) if data.expires_days else None
    sh = Share(token=token, project_id=pid, user_id=user.id, version=ver_no,
               title=(data.title or "").strip()[:160] or p.name, expires_at=expires_at, revoked=False, views=0)
    db.add(sh)
    db.commit()
    db.refresh(sh)
    log_activity(db, user, "share", "创建只读分享：%s v%d（%s）" % (p.name, ver_no, ("%d 天有效" % data.expires_days) if data.expires_days else "长期有效"), pid)
    return {"ok": True, "share": _share_payload(request, sh, p)}


@router.get("/projects/{pid}/shares")
def list_shares(pid: str, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    rows = db.query(Share).filter(Share.project_id == pid, Share.user_id == user.id).order_by(Share.created_at.desc(), Share.id.desc()).all()
    return {"shares": [_share_payload(request, s, p) for s in rows]}


@router.delete("/projects/{pid}/shares/{sid}")
def revoke_share(pid: str, sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    sh = _own_share(db, user, sid)
    if sh.project_id != pid:
        raise HTTPException(status_code=404, detail="分享不存在")
    sh.revoked = True
    db.add(sh)
    db.commit()
    log_activity(db, user, "share", "撤销分享链接（%s）" % (sh.title or ""), pid)
    return {"ok": True}


@router.delete("/shares/{sid}")
def revoke_share_any(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sh = _own_share(db, user, sid)
    sh.revoked = True
    db.add(sh)
    db.commit()
    log_activity(db, user, "share", "撤销分享链接（%s）" % (sh.title or ""), sh.project_id)
    return {"ok": True}


def _active_share(db: Session, token: str) -> tuple[Share, Project, Version]:
    sh = db.query(Share).filter(Share.token == token).first()
    if sh is None or sh.revoked:
        raise HTTPException(status_code=404, detail="分享链接不存在或已撤销")
    if _is_expired(sh):
        raise HTTPException(status_code=410, detail="分享链接已过期")
    p = db.get(Project, sh.project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="分享的项目已不存在")
    v = _find_version(db, sh.project_id, sh.version)
    if v is None:
        raise HTTPException(status_code=404, detail="分享的版本不存在")
    return sh, p, v


def _public_file_url(token: str, name: str) -> str:
    return "/api/public/share/%s/%s" % (token, name)


@router.get("/public/share/{token}")
def public_share_get(token: str, request: Request, db: Session = Depends(get_db)):
    sh, p, v = _active_share(db, token)
    sh.views = int(sh.views or 0) + 1
    db.add(sh)
    db.commit()
    cat = get_category(p.category)
    meta = load_json(v.meta, {}) or {}
    d = version_dir(p.id, v.version)
    has_stl = (d / "model.stl").is_file()
    has_step = (d / "model.step").is_file()
    has_drawing = (d / "drawing.json").is_file()
    has_flat_dxf = (d / "flat.dxf").is_file()
    has_flat_svg = (d / "flat.svg").is_file()
    downloads = []
    if has_stl:
        downloads += [
            {"key": "stl", "label": "STL 模型", "ext": "stl", "url": _public_file_url(token, "model.stl")},
            {"key": "3mf", "label": "3MF 打印文件", "ext": "3mf", "url": _public_file_url(token, "model.3mf")},
        ]
    if has_step:
        downloads.append({"key": "step", "label": "STEP 模型", "ext": "step", "url": _public_file_url(token, "model.step")})
    if has_flat_dxf:
        downloads.append({"key": "flat_dxf", "label": "展开/平面 DXF", "ext": "dxf", "url": _public_file_url(token, "flat.dxf")})
    if has_flat_svg:
        downloads.append({"key": "flat_svg", "label": "展开/平面 SVG", "ext": "svg", "url": _public_file_url(token, "flat.svg")})
    if has_drawing:
        downloads += [
            {"key": "drawing_pdf", "label": "工程图 PDF", "ext": "pdf", "url": _public_file_url(token, "drawing.pdf")},
            {"key": "drawing_dxf", "label": "工程图 DXF", "ext": "dxf", "url": _public_file_url(token, "drawing.dxf")},
            {"key": "drawing_svg", "label": "工程图 SVG", "ext": "svg", "url": _public_file_url(token, "drawing.svg")},
        ]
    if has_stl:
        downloads += [
            {"key": "bom", "label": "BOM 清单", "ext": "csv", "url": _public_file_url(token, "bom.csv")},
            {"key": "package", "label": "整套图纸打包 ZIP", "ext": "zip", "url": _public_file_url(token, "package.zip")},
        ]
    return {
        "title": sh.title or p.name,
        "project_name": p.name,
        "description": p.description or "",
        "category": p.category, "category_name": cat["name"], "category_color": cat["color"], "category_icon": cat["icon"],
        "version": v.version, "note": v.note or "", "version_created_at": iso(v.created_at),
        "shared_at": iso(sh.created_at), "expires_at": iso(sh.expires_at) if sh.expires_at else None,
        "views": sh.views, "meta": meta, "spec": load_json(v.spec, {}) or {},
        "stl_url": _public_file_url(token, "model.stl") if has_stl else None,
        "step_url": _public_file_url(token, "model.step") if has_step else None,
        "drawing_url": _public_file_url(token, "drawing.svg") if has_drawing else None,
        "flat_svg_url": _public_file_url(token, "flat.svg") if has_flat_svg else None,
        "downloads": downloads,
    }


_QR_ORIGIN_RE = re.compile(r"^https?://[A-Za-z0-9.\-:\[\]]{1,120}(/[A-Za-z0-9._\-/~]{0,80})?$")


@router.get("/public/share/{token}/qr.svg")
def public_share_qr(token: str, request: Request, origin: str | None = None, db: Session = Depends(get_db)):
    sh = db.query(Share).filter(Share.token == token).first()
    if sh is None or sh.revoked:
        raise HTTPException(status_code=404, detail="分享链接不存在或已撤销")
    base = origin.strip() if origin and _QR_ORIGIN_RE.match(origin.strip()) else _base_url(request)
    url = base.rstrip("/") + "/s/" + token
    try:
        from ..vendor import segno

        # 必须输出独立 SVG 文档（带 xmlns），否则 <img> 无法解码（svg_inline 去掉了命名空间）
        import io

        buff = io.BytesIO()
        segno.make(url, error="m").save(
            buff, kind="svg", xmldecl=False, svgns=True, nl=False,
            scale=4, dark="#0b1020", light="#ffffff",
        )
        svg = buff.getvalue().decode("utf-8")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail="二维码生成失败：%s" % str(e)[:80])
    return Response(content=svg, media_type="image/svg+xml; charset=utf-8", headers={"Cache-Control": "no-store"})


_PUBLIC_FILES = {
    "model.stl": "model/stl",
    "model.step": "application/step",
    "flat.dxf": "application/dxf",
    "flat.svg": "image/svg+xml",
    "drawing.dxf": "application/dxf",
}


@router.get("/public/share/{token}/{name}")
def public_share_file(token: str, name: str, db: Session = Depends(get_db)):
    sh, p, v = _active_share(db, token)
    d = version_dir(p.id, v.version)
    meta = load_json(v.meta, {}) or {}
    base = _ascii_name(p.name, "")
    if name in _PUBLIC_FILES:
        path = d / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="文件不存在")
        ext = "." + name.split(".")[-1]
        return FileResponse(str(path), media_type=_PUBLIC_FILES[name],
                            headers={"Content-Disposition": _attachment("%s-v%d%s" % (p.name, v.version, ext), "%s-v%d%s" % (base, v.version, ext))})
    if name == "drawing.svg":
        path = exports.ensure_drawing_svg(p.id, v.version, p, v)
        if path is None:
            raise HTTPException(status_code=404, detail="工程图 SVG 不可用")
        return FileResponse(str(path), media_type="image/svg+xml",
                            headers={"Content-Disposition": _attachment("%s-v%d-drawing.svg" % (p.name, v.version), "%s-v%d-drawing.svg" % (base, v.version))})
    if name == "drawing.pdf":
        path = exports.ensure_drawing_pdf(p.id, v.version, p, v)
        if path is None:
            raise HTTPException(status_code=404, detail="工程图 PDF 不可用")
        return FileResponse(str(path), media_type="application/pdf",
                            headers={"Content-Disposition": _attachment("%s-v%d.pdf" % (p.name, v.version), "%s-v%d.pdf" % (base, v.version))})
    if name == "model.3mf":
        path = exports.ensure_3mf(p.id, v.version)
        if path is None:
            raise HTTPException(status_code=404, detail="模型不存在或转换失败")
        return FileResponse(str(path), media_type="model/3mf",
                            headers={"Content-Disposition": _attachment("%s-v%d.3mf" % (p.name, v.version), "%s-v%d.3mf" % (base, v.version))})
    if name == "bom.csv":
        text = exports.build_bom_csv(meta, p)
        return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": _attachment("%s-v%d-BOM.csv" % (p.name, v.version), "%s-v%d-bom.csv" % (base, v.version))})
    if name == "package.zip":
        path = exports.build_package_zip(p.id, v.version, p, v)
        if path is None:
            raise HTTPException(status_code=404, detail="打包失败")
        return FileResponse(str(path), media_type="application/zip",
                            headers={"Content-Disposition": _attachment("%s-v%d.zip" % (p.name, v.version), "%s-v%d.zip" % (base, v.version))})
    raise HTTPException(status_code=404, detail="文件不存在")


# ─────────────────────────────── API Token ───────────────────────────────

def _token_payload(t: ApiToken) -> dict:
    return {"id": t.id, "name": t.name or "", "prefix": t.prefix or "", "created_at": iso(t.created_at),
            "last_used": iso(t.last_used) if t.last_used else None}


@router.get("/tokens")
def list_tokens(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ApiToken).filter(ApiToken.user_id == user.id).order_by(ApiToken.created_at.desc(), ApiToken.id.desc()).all()
    return {"tokens": [_token_payload(t) for t in rows]}


@router.post("/tokens")
def create_token(data: TokenCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    raw, prefix = new_api_token()
    t = ApiToken(user_id=user.id, name=(data.name or "").strip()[:80] or "API Token", prefix=prefix, token_hash=hash_api_token(raw))
    db.add(t)
    db.commit()
    db.refresh(t)
    log_activity(db, user, "token", "创建 API Token：%s（%s…）" % (t.name, prefix))
    return {"ok": True, "token": raw, "item": _token_payload(t)}


@router.delete("/tokens/{tid}")
def delete_token(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.get(ApiToken, tid)
    if t is None or t.user_id != user.id:
        raise HTTPException(status_code=404, detail="Token 不存在")
    name = t.name
    db.delete(t)
    db.commit()
    log_activity(db, user, "token", "删除 API Token：%s" % name)
    return {"ok": True}


# ─────────────────────────────── 操作日志 ───────────────────────────────

@router.get("/activity")
def get_activity(limit: int = 50, kind: str | None = None, project_id: str | None = None,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit = int(min(max(int(limit), 1), 200))
    q = db.query(Activity).filter(Activity.user_id == user.id)
    if kind:
        q = q.filter(Activity.kind == kind)
    if project_id:
        q = q.filter(Activity.project_id == project_id)
    rows = q.order_by(Activity.id.desc()).limit(limit).all()
    pids = list({r.project_id for r in rows if r.project_id})
    names: dict = {}
    if pids:
        for (pid, nm) in db.query(Project.id, Project.name).filter(Project.id.in_(pids), Project.user_id == user.id).all():
            names[pid] = nm
    out = []
    for r in rows:
        d = activity_payload(r)
        d["project_name"] = names.get(r.project_id, "")
        out.append(d)
    return {"activities": out}
