# -*- coding: utf-8 -*-
"""高级编辑路由：特征树编辑 / 拾取驱动 / 参数配置表 / 2D 约束草图 / 装配 /
工程图编辑 / 直接编辑与布尔 / 钣金折弯表 / 网格打印前处理 / 分支协作 / 外观覆盖 / AI 预览。"""
from __future__ import annotations

import ast
import csv
import difflib
import io
import json
import math
import os
import re
import shutil
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import assembly, config, drawing, materials, mesh_adv, params as params_mod, script_edit, sheet_adv, sketch_solver
from ..categories import get_category
from ..database import get_db
from ..generation import clean_outputs, generate_model, run_to_dir, short_error
from ..models import Branch, Comment, ParamConfig, Project, ProjectSetting, User, Version, new_id, now_utc
from ..security import get_current_user
from ..service import (
    get_owned, iso, load_json, log_activity, next_version, project_detail, project_dir, project_summary, version_dir,
    version_payload,
)
from .generate import _add_message, _fresh_version_dir, _save_model_version
from .projects import _create_project

router = APIRouter(prefix="/api", tags=["advanced"])

_LINE_LOC = re.compile(r"line (\d+)")


# ═══════════════════════════ 公共工具 ═══════════════════════════

def _set_root(pid: str):
    p = project_dir(pid) / "settings"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_setting(db: Session, pid: str, key: str, default=None):
    row = db.query(ProjectSetting).filter(ProjectSetting.project_id == pid, ProjectSetting.key == key).first()
    if row is None:
        return default
    try:
        return json.loads(row.value)
    except Exception:  # noqa: BLE001
        return default


def set_setting(db: Session, pid: str, key: str, value) -> None:
    row = db.query(ProjectSetting).filter(ProjectSetting.project_id == pid, ProjectSetting.key == key).first()
    txt = json.dumps(value, ensure_ascii=False)
    if row is None:
        row = ProjectSetting(project_id=pid, key=key, value=txt)
        db.add(row)
    else:
        row.value = txt
        row.updated_at = now_utc()
    db.commit()


def _brief(meta: dict) -> dict:
    meta = meta or {}
    bb = meta.get("bbox") or [0, 0, 0]
    vol = float(meta.get("volume") or 0)
    area = float(meta.get("area") or 0)
    holes = sum(1 for c in (meta.get("cyl") or []) if isinstance(c, dict) and c.get("kind") == "hole")
    mass = float(meta.get("mass_g") or 0)
    if mass <= 0 and vol > 0:
        mass = vol / 1000.0 * 1.24  # 预览未指定材料时按默认 PLA（1.24 g/cm³）估算
    return {"bbox": [round(float(x), 2) for x in bb[:3]], "volume_cm3": round(vol / 1000.0, 3),
            "area_cm2": round(area / 100.0, 2), "mass_g": round(mass, 2),
            "holes": holes, "solids": int(meta.get("solids") or 1)}


def _estimate(meta: dict, p: Project, material: str | None = None, process: str | None = None) -> dict | None:
    try:
        est = materials.estimate(meta, material, process, p.category, 25, 1000, None)
        return {"material": est["material"]["name"], "process": est["process"]["name"], "mass_g": est["mass_g"],
                "cost_total": est["cost"]["total"], "time_min": est["time_min"]}
    except Exception:  # noqa: BLE001
        return None


def _make_preview(p: Project, code: str) -> dict:
    root = project_dir(p.id) / "previews"
    root.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    out = root / tok
    meta, err = run_to_dir(code, out)
    if err or not meta:
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        loc = script_edit.locate_error(code, err or "")
        msg = short_error(err or "运行失败")
        if loc.get("feature"):
            msg += "（第 %s 行 · %s）" % (loc["feature"]["line"], loc["feature"]["call"])
        raise HTTPException(status_code=400, detail="预览失败：%s" % msg)
    dirs = sorted([d for d in root.iterdir() if d.is_dir()], key=lambda d: d.stat().st_mtime)
    for d in dirs[:-6]:
        if d.name != tok:
            shutil.rmtree(d, ignore_errors=True)
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    base = "/api/projects/%s/previews/%s" % (p.id, tok)
    return {"token": tok, "stl_url": base + "/model.stl", "step_url": base + "/model.step", "meta": _brief(meta)}


def _commit_code(db, p: Project, code: str, note: str, source: str, spec=None):
    nv = next_version(db, p)
    out = _fresh_version_dir(db, p, nv)
    meta, err = run_to_dir(code, out)
    if err or not meta:
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        loc = script_edit.locate_error(code, err or "")
        msg = short_error(err or "运行失败")
        if loc.get("feature"):
            msg += "（第 %s 行 · %s）" % (loc["feature"]["line"], loc["feature"]["call"])
        raise HTTPException(status_code=400, detail="模型构建失败：%s" % msg)
    v = _save_model_version(db, p, nv, code, meta, (note or "高级编辑")[:300], source=source, spec=spec)
    return v


def _result_project(db, p: Project, v: Version, extra: dict | None = None) -> dict:
    out = {"ok": True, "changed": True, "version": version_payload(p.id, v), "project": project_summary(p),
           "detail": project_detail(db, p), "code": p.code or "", "features": script_edit.feature_list(p.code or ""),
           "variables": script_edit.variables(p.code or "")}
    if extra:
        out.update(extra)
    return out


def _validate_code(code: str):
    try:
        ast.parse(code)
    except SyntaxError as e:
        raise HTTPException(status_code=400, detail="脚本语法错误：%s（第 %s 行）" % (e.msg, e.lineno or "?"))


# ═══════════════════════════ ① 特征树编辑 ═══════════════════════════

@router.get("/projects/{pid}/features")
def features_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    code = p.code or ""
    return {"code": code, "features": script_edit.feature_list(code), "variables": script_edit.variables(code),
            "version": p.current_version}


class FeatureEditIn(BaseModel):
    line: int
    values: dict | None = None
    suppress: bool | None = None
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/features/edit")
def feature_edit(pid: str, data: FeatureEditIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    try:
        code = script_edit.edit_feature(p.code or "", data.line, data.values, data.suppress)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    if code.strip() == (p.code or "").strip():
        return {"ok": True, "changed": False, "reply": "没有变化", "features": script_edit.feature_list(code)}
    if data.preview:
        pv = _make_preview(p, code)
        return {"ok": True, "changed": True, "preview": pv, "code": code, "features": script_edit.feature_list(code)}
    what = "抑制" if data.suppress else ("恢复" if data.suppress is False else "修改")
    note = (data.note or "").strip() or ("特征编辑：%s第 %d 行特征" % (what, data.line))
    v = _commit_code(db, p, code, note, "feature")
    _add_message(db, pid, "assistant", "已%s特征并生成 v%d：%s" % (what, v.version, note), "model", v.version)
    log_activity(db, user, "feature", "特征编辑：%s（%s，v%d）" % (p.name, note, v.version), pid)
    return _result_project(db, p, v, {"reply": "已生成 v%d" % v.version})


class FeatureInsertIn(BaseModel):
    after_line: int | None = None
    kind: str
    params: dict = Field(default_factory=dict)
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/features/insert")
def feature_insert(pid: str, data: FeatureInsertIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    try:
        if data.after_line is None:
            code = script_edit.append_feature(p.code or "", data.kind, data.params)
        else:
            code = script_edit.insert_feature(p.code or "", data.after_line, data.kind, data.params)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    if data.preview:
        return {"ok": True, "changed": True, "code": code, "features": script_edit.feature_list(code),
                "preview": _make_preview(p, code)}
    note = (data.note or "").strip() or ("插入特征：%s" % data.kind)
    v = _commit_code(db, p, code, note, "feature")
    _add_message(db, pid, "assistant", "已插入 %s 特征并生成 v%d" % (data.kind, v.version), "model", v.version)
    log_activity(db, user, "feature", "插入特征：%s（%s，v%d）" % (p.name, note, v.version), pid)
    return _result_project(db, p, v, {"reply": "已生成 v%d" % v.version})


class FeatureReorderIn(BaseModel):
    line: int
    direction: str = "up"
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/features/reorder")
def feature_reorder(pid: str, data: FeatureReorderIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    try:
        code = script_edit.reorder_feature(p.code or "", data.line, data.direction)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    if data.preview:
        return {"ok": True, "code": code, "features": script_edit.feature_list(code), "preview": _make_preview(p, code)}
    note = (data.note or "").strip() or "特征重排"
    v = _commit_code(db, p, code, note, "feature")
    log_activity(db, user, "feature", "特征重排：%s（v%d）" % (p.name, v.version), pid)
    return _result_project(db, p, v)


class RollbackIn(BaseModel):
    line: int


@router.post("/projects/{pid}/features/rollback")
def feature_rollback(pid: str, data: RollbackIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    try:
        code = script_edit.prefix_until(p.code or "", data.line)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    pv = _make_preview(p, code)
    pv["code"] = code
    pv["line"] = data.line
    return {"ok": True, "preview": pv}


class ApplyCodeIn(BaseModel):
    code: str
    note: str = ""
    source: str = "manual"


@router.post("/projects/{pid}/code/apply")
def code_apply(pid: str, data: ApplyCodeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """把预览/编辑器里的代码确认落库为新版本。"""
    p = get_owned(db, user, pid)
    code = data.code or ""
    _validate_code(code)
    src = data.source if data.source in ("feature", "sketch", "direct", "manual", "ai", "branch", "merge", "config") else "manual"
    v = _commit_code(db, p, code, data.note or "应用代码", src)
    _add_message(db, pid, "assistant", "已应用代码并生成 v%d" % v.version, "model", v.version)
    log_activity(db, user, "edit", "应用代码：%s（v%d）" % (p.name, v.version), pid)
    return _result_project(db, p, v)


class PreviewCodeIn(BaseModel):
    code: str


@router.post("/projects/{pid}/code/preview")
def code_preview(pid: str, data: PreviewCodeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _validate_code(data.code or "")
    return {"ok": True, "preview": _make_preview(p, data.code or "")}


@router.get("/projects/{pid}/previews/{token}/model.stl")
def preview_stl(pid: str, token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not re.match(r"^[a-f0-9]{8,32}$", token):
        raise HTTPException(status_code=404, detail="预览不存在")
    path = project_dir(p.id) / "previews" / token / "model.stl"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="预览不存在或已过期")
    return FileResponse(str(path), media_type="model/stl", headers={"Cache-Control": "no-store"})


@router.get("/projects/{pid}/previews/{token}/model.step")
def preview_step(pid: str, token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not re.match(r"^[a-f0-9]{8,32}$", token):
        raise HTTPException(status_code=404, detail="预览不存在")
    path = project_dir(p.id) / "previews" / token / "model.step"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="预览不存在或已过期")
    return FileResponse(str(path), media_type="application/step", headers={"Cache-Control": "no-store"})


# ═══════════════════════════ 变量表 ═══════════════════════════

@router.get("/projects/{pid}/variables")
def variables_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    return {"variables": [v for v in script_edit.variables(p.code or "") if v.get("is_const")], "code": p.code or ""}


class VariableIn(BaseModel):
    name: str
    expr: str
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/variables")
def variable_set(pid: str, data: VariableIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    try:
        code, val = script_edit.set_variable(p.code or "", data.name, data.expr)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    if data.preview:
        return {"ok": True, "code": code, "value": val, "variables": script_edit.variables(code),
                "preview": _make_preview(p, code)}
    note = (data.note or "").strip() or ("变量 %s = %s" % (data.name, ("%.4f" % val).rstrip("0").rstrip(".")))
    v = _commit_code(db, p, code, note, "variable")
    log_activity(db, user, "variable", "修改变量：%s（%s，v%d）" % (p.name, note, v.version), pid)
    return _result_project(db, p, v, {"value": val, "reply": "已生成 v%d" % v.version})


# ═══════════════════════════ ② 拾取驱动编辑 ═══════════════════════════

class PickOpIn(BaseModel):
    kind: str
    pick: dict = Field(default_factory=dict)
    params: dict = Field(default_factory=dict)
    after_line: int | None = None
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/pick-op")
def pick_op(pid: str, data: PickOpIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    code = p.code or ""
    pick = data.pick or {}
    c = pick.get("center") or pick.get("meta", {}).get("c") or [0, 0, 0]
    try:
        cx, cy, cz = (float(c[i]) for i in range(3))
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="拾取位置无效")
    prm = dict(data.params or {})
    prm.setdefault("x", cx)
    prm.setdefault("y", cy)
    prm.setdefault("z", cz)
    kind = (data.kind or "").lower()
    meta = pick.get("meta") if isinstance(pick.get("meta"), dict) else {}
    pick_type = str(pick.get("type") or "").lower()
    face_t = str(meta.get("t") or "").lower()
    nrm = meta.get("nrm") if isinstance(meta.get("nrm"), (list, tuple)) and len(meta.get("nrm")) >= 3 else None
    nrm_v = [float(nrm[i]) for i in range(3)] if nrm is not None else None
    if kind in ("fillet", "chamfer"):
        # 优先精确定位到拾取的边（或点面时附带的最近边）：只选离目标最近的那一条边，
        # 避免容差范围把相邻/相交的其它边一并选入导致倒圆/倒角失败。
        ec = meta.get("edge_center") or pick.get("edge_center")
        if isinstance(ec, (list, tuple)) and len(ec) >= 3:
            try:
                e0, e1, e2 = float(ec[0]), float(ec[1]), float(ec[2])
                cx, cy, cz = e0, e1, e2
                # 前端表单可能仍带着默认 selector（如 vertical），拾取模式必须强制覆写
                prm["selector"] = "nearest"
            except (TypeError, ValueError):
                prm["selector"] = "near"
        else:
            prm["selector"] = "near"
        prm["x"], prm["y"], prm["z"] = cx, cy, cz
        prm.setdefault("tol", 1.5)
    elif kind == "hole":
        if pick_type == "edge" or (face_t and face_t != "plane"):
            raise HTTPException(status_code=400, detail="打孔需要拾取平面：请点击模型上的平面表面")
        # 从拾取面向实体内部钻孔：法向沿轴正向则沿 -轴钻，反向则沿 +轴钻
        axis = str(prm.get("axis", "z") or "z").lower()
        if axis not in ("x", "y", "z"):
            axis = "z"
        prm["axis"] = axis
        inward = -1.0
        if nrm_v is not None:
            try:
                inward = -1.0 if float(nrm_v[{"x": 0, "y": 1, "z": 2}[axis]]) > 0 else 1.0
            except (TypeError, ValueError):
                inward = -1.0
            prm["nrm"] = nrm_v
        prm["dir"] = inward
        thr = prm.get("through")
        if thr is True or str(thr or "").lower() in ("yes", "true", "1", "through"):
            prm["depth"] = 1000.0
    elif kind == "shell":
        # 拾取面开口：按拾取面法向切掉该侧壁面，保留其余封闭壳体
        if pick_type == "face" and nrm_v is not None:
            prm["opening"] = "pick"
            prm["nrm"] = nrm_v
    elif kind == "draft":
        if pick_type == "face":
            prm["selector"] = "pick"
            if nrm_v is not None:
                prm["nrm"] = nrm_v
    elif kind == "replace_face":
        if pick_type != "face" or (face_t and face_t != "plane"):
            raise HTTPException(status_code=400, detail="替换面需要拾取平面：请点击模型上的平面表面")
        if nrm_v is not None:
            prm["nrm"] = nrm_v
        axis = str(prm.get("axis") or "").lower()
        if axis not in ("x", "y", "z"):
            if nrm_v is not None:
                axis = "xyz"[max(range(3), key=lambda i: abs(nrm_v[i]))]
            else:
                axis = "z"
            prm["axis"] = axis
        if prm.get("offset") in (None, ""):
            prm["offset"] = (cx, cy, cz)[{"x": 0, "y": 1, "z": 2}[axis]]
    elif kind in ("delete_blend", "resize_blend"):
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="删除/调整圆角需要拾取圆角面（圆柱面）或倒角面（平面）：请点击模型表面")
        if face_t and face_t not in ("plane", "cylinder"):
            raise HTTPException(status_code=400, detail="仅支持圆角面（圆柱面）或倒角面（平面）：当前拾取的不是圆角/倒角面")
    elif kind == "offset_region":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="偏置区域需要拾取平面或完整圆柱面：请点击模型表面")
        if face_t and face_t not in ("plane", "cylinder"):
            raise HTTPException(status_code=400, detail="偏置区域仅支持平面或完整圆柱面（其他曲面请用整体偏置/加厚）")
    elif kind == "thicken_face":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="曲面加厚需要拾取模型表面：请点击要加厚的面（平面、圆柱面、圆角或曲面）")
    elif kind == "rotate_face":
        if pick_type != "face" or (face_t and face_t != "plane"):
            raise HTTPException(status_code=400, detail="旋转面（倾斜）需要拾取平面：请点击模型上的平面表面")
        axis = str(prm.get("axis") or "").lower()
        if axis not in ("x", "y", "z"):
            if nrm_v is not None:
                ax = max(range(3), key=lambda i: abs(nrm_v[i]))
                axis = ("y", "x", "y")[ax]
            else:
                axis = "y"
            prm["axis"] = axis
    elif kind == "delete_face":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="删除面需要拾取模型表面：请点击要移除的面")
    elif kind == "pattern_face":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="阵列面需要拾取圆柱孔或圆柱凸台的侧面：请点击模型上的圆柱面")
        if face_t and face_t != "cylinder":
            raise HTTPException(status_code=400, detail="阵列面仅支持圆柱孔或圆柱凸台：当前拾取的不是圆柱面")
    elif kind == "move_face":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="移动面需要拾取模型表面：请点击要移动的平面或完整圆柱面")
        if face_t and face_t not in ("plane", "cylinder"):
            raise HTTPException(status_code=400, detail="移动面仅支持平面或完整圆柱面（其他曲面请用整体偏置/加厚）")
    elif kind == "copy_face":
        if pick_type != "face" or (face_t and face_t != "plane"):
            raise HTTPException(status_code=400, detail="复制面需要拾取平面：请点击模型上的平面表面")
    elif kind == "move_edge":
        if pick_type != "edge":
            raise HTTPException(status_code=400, detail="移动边需要拾取边：请点击模型上由两个平面相交形成的直线边")
    elif kind == "offset_edge":
        if pick_type != "edge":
            raise HTTPException(status_code=400, detail="偏置边需要拾取边：请点击模型上由两个平面相交形成的直线边")
    elif kind == "variable_fillet":
        if pick_type != "edge":
            raise HTTPException(status_code=400, detail="可变圆角需要拾取边：请点击要倒可变圆角的直线边")
    elif kind == "sheet_flange":
        if pick_type != "edge":
            raise HTTPException(status_code=400, detail="边法兰需要拾取边：请点击板面的直线边")
    elif kind == "blend_faces":
        if pick_type != "face":
            raise HTTPException(status_code=400, detail="面倒圆需要拾取两个相邻的面：请依次点击两个面")
        for k in ("x1", "y1", "z1", "x2", "y2", "z2"):
            if prm.get(k) is None or prm.get(k) == "":
                raise HTTPException(status_code=400, detail="面倒圆需要两个拾取点：请依次拾取两个相邻的面（或填写两组坐标）")
    elif kind == "loft_faces":
        if pick_type != "face" or (face_t and face_t != "plane"):
            raise HTTPException(status_code=400, detail="面间放样/混合需要拾取两个平面截面：请依次点击两个平面表面")
        for k in ("x1", "y1", "z1", "x2", "y2", "z2"):
            if prm.get(k) is None or prm.get(k) == "":
                raise HTTPException(status_code=400, detail="面间放样/混合需要两个拾取点：请依次拾取两个平面截面（或填写两组坐标）")
    elif kind == "sweep_along":
        if pick_type == "face" and face_t and face_t != "plane":
            raise HTTPException(status_code=400, detail="沿边扫掠的截面需要拾取平面：请点击模型上的平面表面")
        if pick_type not in ("face", "edge"):
            raise HTTPException(status_code=400, detail="沿边扫掠需要拾取一个平面作为截面、一条边作为路径")
        for k in ("x1", "y1", "z1", "x2", "y2", "z2"):
            if prm.get(k) is None or prm.get(k) == "":
                raise HTTPException(status_code=400, detail="沿边扫掠需要两组拾取点：请先拾取一个平面作为截面，再拾取一条边作为路径（或填写两组坐标）")
    elif kind == "mirror":
        if pick_type == "face":
            if face_t and face_t != "plane":
                raise HTTPException(status_code=400, detail="镜像需要拾取平面：请点击模型上的平面作为镜像面")
            if nrm_v is not None:
                prm["use_pick_plane"] = True
                prm["nrm"] = nrm_v
    elif kind in ("split", "trim"):
        if pick_type == "face" and nrm_v is not None:
            prm["use_pick_plane"] = True
            prm["nrm"] = nrm_v
    try:
        snippet = script_edit.op_snippet(kind, prm)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    line = data.after_line
    if line is None:
        # 默认追加到脚本最后（在所有造型语句之后）
        new_code = script_edit.append_lines(code, snippet)
    else:
        new_code = script_edit.insert_lines_after(code, line, snippet)
    _validate_code(new_code)
    if data.preview:
        return {"ok": True, "code": new_code, "features": script_edit.feature_list(new_code),
                "preview": _make_preview(p, new_code)}
    note = (data.note or "").strip() or ("拾取编辑：%s" % kind)
    v = _commit_code(db, p, new_code, note, "direct")
    _add_message(db, pid, "assistant", "已按拾取元素执行 %s（v%d）" % (kind, v.version), "model", v.version)
    log_activity(db, user, "pickop", "拾取编辑：%s（%s，v%d）" % (p.name, kind, v.version), pid)
    return _result_project(db, p, v, {"reply": "已生成 v%d" % v.version})


class DirectOpIn(BaseModel):
    op: str
    params: dict = Field(default_factory=dict)
    preview: bool = False
    note: str = ""


@router.post("/projects/{pid}/direct-op")
def direct_op(pid: str, data: DirectOpIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """直接编辑与布尔：整体偏移/抽壳/增厚、倒圆倒角、基本体加减、分割/炸开/合并/镜像/阵列。"""
    p = get_owned(db, user, pid)
    try:
        snippet = script_edit.op_snippet(data.op, data.params or {})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    code = script_edit.append_lines(p.code or "", snippet)
    _validate_code(code)
    if data.preview:
        return {"ok": True, "code": code, "features": script_edit.feature_list(code), "preview": _make_preview(p, code)}
    note = (data.note or "").strip() or ("直接编辑：%s" % data.op)
    v = _commit_code(db, p, code, note, "direct")
    _add_message(db, pid, "assistant", "已执行直接编辑 %s（v%d）" % (data.op, v.version), "model", v.version)
    log_activity(db, user, "direct", "直接编辑：%s（%s，v%d）" % (p.name, data.op, v.version), pid)
    return _result_project(db, p, v, {"reply": "已生成 v%d" % v.version})


# ═══════════════════════════ ③ 参数配置表 ═══════════════════════════

def _cfg_payload(c: ParamConfig) -> dict:
    return {"id": c.id, "name": c.name, "values": load_json(c.values, {}) or {}, "note": c.note or "",
            "meta": load_json(c.meta, {}) or {}, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}


def _cfg_meta(db, user, p: Project, code: str, meta: dict) -> dict:
    ap = get_setting(db, p.id, "appearance", {}) or {}
    mat = ap.get("material") if isinstance(ap, dict) else None
    proc = ap.get("process") if isinstance(ap, dict) else None
    out = _brief(meta)
    est = _estimate(meta, p, mat, proc)
    if est:
        out["estimate"] = est
    out["code"] = code
    return out


@router.get("/projects/{pid}/configs")
def configs_list(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    rows = db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.user_id == user.id) \
        .order_by(ParamConfig.id.asc()).all()
    return {"configs": [_cfg_payload(c) for c in rows], "schema": params_mod.parse_params(p.code or "")}


class ConfigIn(BaseModel):
    name: str
    values: dict = Field(default_factory=dict)
    note: str = ""


@router.post("/projects/{pid}/configs")
def config_create(pid: str, data: ConfigIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    name = (data.name or "").strip()[:80]
    if not name:
        raise HTTPException(status_code=400, detail="配置名称不能为空")
    if db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.name == name).first():
        raise HTTPException(status_code=400, detail="同名的参数配置已存在")
    c = ParamConfig(user_id=user.id, project_id=p.id, name=name, values=json.dumps(data.values or {}, ensure_ascii=False),
                    note=(data.note or "")[:300])
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"ok": True, "config": _cfg_payload(c)}


@router.patch("/projects/{pid}/configs/{cid}")
def config_update(pid: str, cid: int, data: ConfigIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    c = db.query(ParamConfig).filter(ParamConfig.id == cid, ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).first()
    if c is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    name = (data.name or "").strip()[:80] or c.name
    dup = db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.name == name, ParamConfig.id != c.id).first()
    if dup:
        raise HTTPException(status_code=400, detail="同名的参数配置已存在")
    c.name = name
    c.values = json.dumps(data.values or {}, ensure_ascii=False)
    c.note = (data.note or "")[:300]
    c.updated_at = now_utc()
    db.commit()
    db.refresh(c)
    return {"ok": True, "config": _cfg_payload(c)}


@router.delete("/projects/{pid}/configs/{cid}")
def config_delete(pid: str, cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    c = db.query(ParamConfig).filter(ParamConfig.id == cid, ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).first()
    if c is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    db.delete(c)
    db.commit()
    return {"ok": True}


def _apply_cfg_values(code: str, values: dict, schema: list[dict]):
    # 只保留合法 schema 名称，数值化
    by = {s["name"]: s for s in schema}
    changes = {}
    rejected = []
    for k, v in (values or {}).items():
        sp = by.get(k)
        if not sp:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            rejected.append({"name": k, "reason": "不是数字"})
            continue
        if not math.isfinite(fv) or fv < float(sp["min"]) or fv > float(sp["max"]):
            rejected.append({"name": k, "reason": "超出范围 %s~%s" % (sp["min"], sp["max"])})
            continue
        changes[k] = fv
    new_code, applied, rej2 = params_mod.apply_params(code, changes, schema)
    return new_code, applied, rejected + rej2


@router.post("/projects/{pid}/configs/{cid}/apply")
def config_apply(pid: str, cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 preview: bool = Query(False)):
    p = get_owned(db, user, pid)
    c = db.query(ParamConfig).filter(ParamConfig.id == cid, ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).first()
    if c is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    code = p.code or ""
    schema = params_mod.parse_params(code)
    values = load_json(c.values, {}) or {}
    new_code, applied, rejected = _apply_cfg_values(code, values, schema)
    if rejected:
        raise HTTPException(status_code=400, detail="配置中的参数不合法：" + "；".join(
            "%s %s" % (r["name"], r["reason"]) for r in rejected[:4]))
    if preview:
        return {"ok": True, "code": new_code, "preview": _make_preview(p, new_code)}
    if new_code.strip() == code.strip():
        return {"ok": True, "changed": False, "reply": "配置参数与当前模型一致，无需重建", "config": _cfg_payload(c)}
    note = "参数配置：%s" % c.name
    v = _commit_code(db, p, new_code, note, "config")
    # 记录摘要
    meta = load_json(v.meta, {}) or {}
    brief = _cfg_meta(db, user, p, new_code, meta)
    brief["version"] = v.version
    brief.pop("code", None)
    c.meta = json.dumps(brief, ensure_ascii=False)
    c.updated_at = now_utc()
    db.commit()
    _add_message(db, pid, "assistant", "已应用参数配置「%s」并生成 v%d" % (c.name, v.version), "model", v.version)
    log_activity(db, user, "config", "应用参数配置：%s（%s，v%d）" % (p.name, c.name, v.version), pid)
    return _result_project(db, p, v, {"config": _cfg_payload(c), "reply": "已应用配置「%s」→ v%d" % (c.name, v.version)})


@router.post("/projects/{pid}/configs/compare")
def configs_compare(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    rows = db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).order_by(ParamConfig.id.asc()).all()
    if not rows:
        return {"columns": [], "rows": []}
    base_code = p.code or ""
    schema = params_mod.parse_params(base_code)
    # 当前外观/材料作为估算口径
    ap = get_setting(db, p.id, "appearance", {}) or {}
    mat = ap.get("material") if isinstance(ap, dict) else None
    proc = ap.get("process") if isinstance(ap, dict) else None
    tmp_root = project_dir(p.id) / "_cfg_compare"
    tmp_root.mkdir(parents=True, exist_ok=True)
    columns = []
    for c in rows:
        values = load_json(c.values, {}) or {}
        new_code, applied, rejected = _apply_cfg_values(base_code, values, schema)
        col = {"id": c.id, "name": c.name, "ok": False, "bbox": None, "volume_cm3": None, "area_cm2": None,
               "mass_g": None, "cost_total": None, "estimate": None, "error": None}
        if rejected:
            col["error"] = "参数不合法：" + "；".join("%s %s" % (r["name"], r["reason"]) for r in rejected[:2])
            columns.append(col)
            continue
        out = tmp_root / ("c%d" % c.id)
        if out.exists():
            shutil.rmtree(out, ignore_errors=True)
        try:
            meta, err = run_to_dir(new_code, out)
            if meta and not err:
                brief = _brief(meta)
                col.update(brief)
                est = _estimate(meta, p, mat, proc)
                if est:
                    col["estimate"] = est
                    col["cost_total"] = est.get("cost_total")
                col["ok"] = True
            else:
                col["error"] = short_error(err or "构建失败")
        except Exception as e:  # noqa: BLE001
            col["error"] = str(e)[:200]
        finally:
            clean_outputs(out)
            shutil.rmtree(out, ignore_errors=True)
        columns.append(col)
    shutil.rmtree(tmp_root, ignore_errors=True)
    # 行：每个参数名 + 指标
    keys = []
    for c in rows:
        for k in (load_json(c.values, {}) or {}).keys():
            if k not in keys:
                keys.append(k)
    labels = {s["name"]: s.get("label") or s["name"] for s in schema}
    param_rows = []
    for k in keys:
        param_rows.append({"key": k, "label": labels.get(k, k),
                           "values": [(load_json(c.values, {}) or {}).get(k) for c in rows]})
    metrics = [
        ("bbox_x", "外形长 X (mm)", [c["bbox"][0] if c["ok"] and c.get("bbox") else None for c in columns]),
        ("bbox_y", "外形宽 Y (mm)", [c["bbox"][1] if c["ok"] and c.get("bbox") else None for c in columns]),
        ("bbox_z", "外形高 Z (mm)", [c["bbox"][2] if c["ok"] and c.get("bbox") else None for c in columns]),
        ("volume_cm3", "体积 (cm³)", [c["volume_cm3"] for c in columns]),
        ("area_cm2", "表面积 (cm²)", [c["area_cm2"] for c in columns]),
        ("mass_g", "估算质量 (g)", [c["mass_g"] for c in columns]),
        ("cost_total", "估算成本 (元)", [c["cost_total"] for c in columns]),
        ("state", "重建状态", ["成功" if c["ok"] else ("失败：" + (c.get("error") or "")) for c in columns]),
    ]
    return {"columns": columns, "param_rows": param_rows, "metric_rows": [{"key": k, "label": l, "values": v} for k, l, v in metrics]}


@router.post("/projects/{pid}/configs/rebuild-all")
def configs_rebuild_all(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    rows = db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).order_by(ParamConfig.id.asc()).all()
    if not rows:
        raise HTTPException(status_code=400, detail="还没有参数配置")
    results = []
    for c in rows:
        schema = params_mod.parse_params(p.code or "")
        values = load_json(c.values, {}) or {}
        new_code, applied, rejected = _apply_cfg_values(p.code or "", values, schema)
        item = {"id": c.id, "name": c.name, "ok": False}
        if rejected:
            item["error"] = "参数不合法：" + "；".join("%s %s" % (r["name"], r["reason"]) for r in rejected[:2])
            results.append(item)
            continue
        if new_code.strip() == (p.code or "").strip():
            item.update({"ok": True, "skipped": True, "version": p.current_version})
            results.append(item)
            continue
        try:
            v = _commit_code(db, p, new_code, "批量重建配置：%s" % c.name, "config")
            meta = load_json(v.meta, {}) or {}
            brief = _cfg_meta(db, user, p, new_code, meta)
            brief["version"] = v.version
            brief.pop("code", None)
            c.meta = json.dumps(brief, ensure_ascii=False)
            c.updated_at = now_utc()
            db.commit()
            item.update({"ok": True, "version": v.version, "meta": brief})
        except HTTPException as e:
            item["error"] = str(e.detail)
        results.append(item)
    log_activity(db, user, "config", "批量重建参数配置：%s（%d 项）" % (p.name, len(results)), pid)
    return {"ok": True, "results": results, "detail": project_detail(db, p), "project": project_summary(p)}


@router.get("/projects/{pid}/configs/export.csv")
def configs_export_csv(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    rows = db.query(ParamConfig).filter(ParamConfig.project_id == p.id, ParamConfig.user_id == user.id).order_by(ParamConfig.id.asc()).all()
    schema = params_mod.parse_params(p.code or "")
    names = [s["name"] for s in schema]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["配置名称", "备注"] + names + ["体积(cm³)", "质量(g)", "成本(元)", "版本"])
    for c in rows:
        vals = load_json(c.values, {}) or {}
        m = load_json(c.meta, {}) or {}
        est = m.get("estimate") or {}
        w.writerow([c.name, c.note or ""] + [vals.get(n, "") for n in names]
                   + [m.get("volume_cm3", ""), est.get("mass_g", ""), est.get("cost_total", ""), m.get("version", "")])
    return Response(content="\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="configs.csv"'})


# ═══════════════════════════ ④ 2D 约束草图 ═══════════════════════════

@router.get("/sketch/default")
def sketch_default(user: User = Depends(get_current_user)):
    return {"sketch": sketch_solver.default_sketch()}


@router.get("/projects/{pid}/sketch")
def sketch_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    sk = get_setting(db, p.id, "sketch", None)
    return {"sketch": sk, "default": sketch_solver.default_sketch()}


class SketchIn(BaseModel):
    sketch: dict


@router.put("/projects/{pid}/sketch")
def sketch_put(pid: str, data: SketchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    set_setting(db, p.id, "sketch", data.sketch or {})
    return {"ok": True}


class SketchSolveIn(BaseModel):
    sketch: dict


@router.post("/projects/{pid}/sketch/solve")
def sketch_solve(pid: str, data: SketchSolveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    return sketch_solver.solve(data.sketch or {})


class SketchBuildIn(BaseModel):
    sketch: dict
    feature: str = "extrude"
    params: dict = Field(default_factory=dict)
    preview: bool = False
    note: str = ""
    save: bool = True


@router.post("/projects/{pid}/sketch/build")
def sketch_build(pid: str, data: SketchBuildIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    res = sketch_solver.solve(data.sketch or {})
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "草图约束未收敛，无法生成模型")
    prm = dict(data.params or {})
    combo = str(prm.get("combine") or "new").lower()
    cur_code = (p.code or "").rstrip()
    if combo in ("add", "cut", "intersect"):
        if "result" not in cur_code:
            raise HTTPException(status_code=400,
                                detail="当前项目脚本不是 result 建模格式，无法合并/切除，请选择「新建模型」")
        try:
            snippet = sketch_solver.sketch_to_code(res["sketch"], data.feature, prm)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        code = cur_code + "\n\n" + snippet
    else:
        prm["combine"] = "new"
        try:
            code = sketch_solver.sketch_to_code(res["sketch"], data.feature, prm)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    if data.save:
        set_setting(db, p.id, "sketch", res["sketch"])
    if data.preview:
        return {"ok": True, "code": code, "sketch": res["sketch"], "preview": _make_preview(p, code)}
    note = (data.note or "").strip() or ("草图建模：%s" % data.feature)
    v = _commit_code(db, p, code, note, "sketch")
    _add_message(db, pid, "assistant", "已由约束草图生成模型（v%d）" % v.version, "model", v.version)
    log_activity(db, user, "sketch", "草图建模：%s（v%d）" % (p.name, v.version), pid)
    return _result_project(db, p, v, {"sketch": res["sketch"], "reply": "已生成 v%d" % v.version})


class SketchProjectIn(BaseModel):
    name: str = ""
    sketch: dict
    feature: str = "extrude"
    params: dict = Field(default_factory=dict)
    category: str = "mechanical"


@router.post("/sketch/project")
def sketch_new_project(data: SketchProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = sketch_solver.solve(data.sketch or {})
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "草图约束未收敛")
    prm = dict(data.params or {})
    prm["combine"] = "new"
    try:
        code = sketch_solver.sketch_to_code(res["sketch"], data.feature, prm)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _validate_code(code)
    cat = data.category if data.category in ("mechanical", "plastic", "sheet", "pcb", "general") else "mechanical"
    p = _create_project(db, user, data.name or "草图零件", cat, code, "由 2D 约束草图创建", "sketch", "model",
                        "已由约束草图创建模型。")
    set_setting(db, p.id, "sketch", res["sketch"])
    log_activity(db, user, "create", "草图新建项目：%s" % p.name, p.id)
    return project_detail(db, p)


# ═══════════════════════════ ⑤ 装配模式 ═══════════════════════════

def _load_item_tris(db, user, it: dict):
    ref = db.query(Project).filter(Project.id == str(it.get("project") or ""), Project.user_id == user.id).first()
    if ref is None:
        raise HTTPException(status_code=400, detail="装配项「%s」引用的项目不存在" % (it.get("name") or ""))
    ver = int(it.get("version") or ref.current_version or 1)
    stl = version_dir(ref.id, ver) / "model.stl"
    if not stl.is_file():
        # 退回到当前版本
        stl = version_dir(ref.id, ref.current_version) / "model.stl"
    if not stl.is_file():
        raise HTTPException(status_code=400, detail="装配项「%s」缺少 STL 模型" % (it.get("name") or ""))
    tris = mesh_adv.read_stl_bytes(stl.read_bytes())
    return ref, tris, stl.parent


def _assembly_geometry(db, user, items: list[dict]):
    out = []
    for it in items or []:
        item = dict(it)
        if not item.get("id"):
            item["id"] = new_id()[:10]
        ref, tris, vdir = _load_item_tris(db, user, item)
        item["_ref_name"] = ref.name
        # 面级配合所需的模型局部特征（坐标系与 STL 一致）与旋转中心（STL 顶点均值，与 assembly.transform 相同）
        item["_center"] = [round(float(x), 4) for x in tris.reshape(-1, 3).mean(axis=0)]
        step = vdir / "model.step"
        item["_feats"] = assembly.extract_step_features(str(step)) if step.is_file() else []
        item["_tris"] = assembly.transform(tris, item)
        mp = assembly.mass_props(item["_tris"])
        item["_props"] = mp
        out.append(item)
    return out


def _assembly_payload(items: list[dict], mates: list[dict], db, user, check: bool = True) -> dict:
    geo = _assembly_geometry(db, user, items)
    res_items = []
    total_vol = total_mass = 0.0
    cen_acc = [0.0, 0.0, 0.0]
    gmin, gmax = None, None
    density_default = 0.001  # g/mm3 (~1.0 g/cm3)
    import numpy as _np
    mom_acc = _np.zeros((3, 3))
    grp_acc: dict[str, dict] = {}
    for it in geo:
        mp = it["_props"]
        dens = float(it.get("density") or 1.0) * 0.001  # g/cm3 -> g/mm3
        mass = mp["volume_mm3"] * dens
        iner = [[float(v) * dens for v in row] for row in (mp.get("inertia") or [[0.0] * 3 for _ in range(3)])]
        princ = [round(float(v) * dens, 2) for v in (mp.get("principal") or [0.0, 0.0, 0.0])]
        c_i = _np.array(mp["centroid"], dtype=float)
        mom_acc += _np.array(iner) + mass * (float(c_i @ c_i) * _np.eye(3) - _np.outer(c_i, c_i))
        grp = str(it.get("group") or "").strip()[:80]
        if grp:
            ga = grp_acc.setdefault(grp, {"name": grp, "count": 0, "volume_cm3": 0.0, "mass_g": 0.0,
                                          "_c": _np.zeros(3), "_ids": []})
            ga["count"] += 1
            ga["volume_cm3"] += mp["volume_mm3"] / 1000.0
            ga["mass_g"] += mass
            ga["_c"] += c_i * mass
            ga["_ids"].append(it["id"])
        total_vol += mp["volume_mm3"]
        total_mass += mass
        for k in range(3):
            cen_acc[k] += mp["centroid"][k] * mass
        bb = mp.get("bbox")
        if bb:
            gmin = bb["min"][:] if gmin is None else [min(gmin[k], bb["min"][k]) for k in range(3)]
            gmax = bb["max"][:] if gmax is None else [max(gmax[k], bb["max"][k]) for k in range(3)]
        res_items.append({
            "id": it["id"], "name": it.get("name") or it["_ref_name"], "project": it.get("project"),
            "version": int(it.get("version") or 0), "ref_name": it["_ref_name"], "color": it.get("color") or "",
            "density": float(it.get("density") or 1.0), "x": float(it.get("x", 0) or 0), "y": float(it.get("y", 0) or 0),
            "z": float(it.get("z", 0) or 0), "rx": float(it.get("rx", 0) or 0), "ry": float(it.get("ry", 0) or 0),
            "rz": float(it.get("rz", 0) or 0), "visible": bool(it.get("visible", True)),
            "volume_cm3": round(mp["volume_mm3"] / 1000.0, 3), "area_cm2": round(mp["area_mm2"] / 100.0, 2),
            "mass_g": round(mass, 2), "centroid": mp["centroid"], "bbox": mp.get("bbox"),
            "inertia": [[round(v, 2) for v in row] for row in iner], "principal": princ,
            "center": it.get("_center"), "feats": it.get("_feats") or [],
            "group": str(it.get("group") or "").strip()[:80],
            # 零件属性（用于装配明细 BOM）
            "part_no": str(it.get("part_no") or "").strip()[:80],
            "material": str(it.get("material") or "").strip()[:80],
            "supplier": str(it.get("supplier") or "").strip()[:80],
            "note": str(it.get("note") or "").strip()[:200],
        })
    inter = []
    if check:
        for i in range(len(geo)):
            for j in range(i + 1, len(geo)):
                a, b = geo[i], geo[j]
                r = assembly.interference(a["_tris"], b["_tris"])
                if r.get("overlap"):
                    inter.append({"a": a["id"], "b": b["id"], "a_name": res_items[i]["name"], "b_name": res_items[j]["name"],
                                  "volume_mm3": r["volume_mm3"], "bbox": r.get("bbox")})
    total_cen = [round(cen_acc[k] / total_mass, 3) for k in range(3)] if total_mass > 1e-9 else [0, 0, 0]
    # 总惯性张量平移到总质心（平行轴定理）
    tc = _np.array(total_cen, dtype=float)
    mom_acc = mom_acc - total_mass * (float(tc @ tc) * _np.eye(3) - _np.outer(tc, tc))
    mom_acc = 0.5 * (mom_acc + mom_acc.T)
    try:
        t_princ = _np.sort(_np.maximum(0.0, _np.linalg.eigvalsh(mom_acc)))
    except Exception:  # noqa: BLE001
        t_princ = _np.diag(mom_acc)
    groups = []
    for g in grp_acc.values():
        gc = [round(float(x), 3) for x in (g["_c"] / g["mass_g"])] if g["mass_g"] > 1e-9 else [0, 0, 0]
        groups.append({"name": g["name"], "count": g["count"], "volume_cm3": round(g["volume_cm3"], 3),
                       "mass_g": round(g["mass_g"], 2), "centroid": gc, "ids": g["_ids"]})
    return {
        "items": res_items, "mates": mates or [], "interferences": inter,
        "total": {"count": len(res_items), "volume_cm3": round(total_vol / 1000.0, 3), "mass_g": round(total_mass, 2),
                  "centroid": total_cen, "bbox": {"min": gmin or [0, 0, 0], "max": gmax or [0, 0, 0]},
                  "inertia": [[round(float(v), 2) for v in row] for row in mom_acc.tolist()],
                  "principal": [round(float(v), 2) for v in t_princ]},
        "groups": groups,
        "ok": len(inter) == 0,
        "bom": assembly_bom(res_items),
    }


def assembly_bom(items: list[dict]) -> list[dict]:
    """按图号/名称/材料/密度/来源版本归类装配零件，生成明细表行（同规格合并数量）。"""
    groups: dict[tuple, dict] = {}
    for it in items or []:
        if not it.get("visible", True):
            continue
        part_no = str(it.get("part_no") or "").strip()
        name = str(it.get("name") or it.get("ref_name") or "").strip()
        material = str(it.get("material") or "").strip()
        supplier = str(it.get("supplier") or "").strip()
        dens = round(float(it.get("density") or 1.0), 4)
        key = (part_no, name, material, supplier, it.get("project"), int(it.get("version") or 0), dens)
        g = groups.get(key)
        if g is None:
            g = {
                "part_no": part_no, "name": name, "material": material, "supplier": supplier,
                "project": it.get("project"), "version": int(it.get("version") or 0),
                "ref_name": it.get("ref_name") or "", "density": dens,
                "qty": 0, "mass_g": round(float(it.get("mass_g") or 0.0), 2),
                "volume_cm3": round(float(it.get("volume_cm3") or 0.0), 3),
                "note": str(it.get("note") or "").strip(),
            }
            groups[key] = g
        g["qty"] += 1
    rows = []
    for i, g in enumerate(sorted(groups.values(), key=lambda x: (x["part_no"] == "", x["part_no"], x["name"])), 1):
        total_mass = round(g["mass_g"] * g["qty"], 2)
        rows.append({
            "no": i, "part_no": g["part_no"], "name": g["name"], "qty": g["qty"],
            "material": g["material"], "supplier": g["supplier"], "density": g["density"],
            "unit_mass_g": g["mass_g"], "total_mass_g": total_mass, "mass_g": g["mass_g"],
            "volume_cm3": g["volume_cm3"], "total_volume_cm3": round(g["volume_cm3"] * g["qty"], 3),
            "note": g["note"], "project": g["project"], "version": g["version"], "ref_name": g["ref_name"],
            "spec": (g["ref_name"] + " v%d" % g["version"]) if g["ref_name"] else "",
        })
    return rows


@router.get("/projects/{pid}/assembly/bom.csv")
def assembly_bom_csv(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    try:
        out = _assembly_payload(cfg.get("items") or [], [], db, user, check=False)
        rows = out.get("bom") or []
    except HTTPException:
        rows = []
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["序号", "图号", "名称", "数量", "材料", "供应来源", "密度(g/cm³)", "单重(g)", "总重(g)", "单件体积(cm³)", "来源项目/版本", "备注"])
    for r in rows:
        w.writerow([r["no"], r["part_no"], r["name"], r["qty"], r["material"], r["supplier"], r["density"],
                    r["unit_mass_g"], r["total_mass_g"], r["volume_cm3"], r["spec"], r["note"]])
    tot = round(sum(float(r["total_mass_g"] or 0) for r in rows), 2)
    w.writerow(["合计", "", "%d 项" % len(rows), sum(int(r["qty"] or 0) for r in rows), "", "", "", "", tot, "", "", ""])
    return Response(content="\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="assembly_bom.csv"'})


@router.get("/projects/{pid}/assembly")
def assembly_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    try:
        data = _assembly_payload(cfg.get("items") or [], cfg.get("mates") or [], db, user)
    except HTTPException:
        data = {"items": [], "mates": cfg.get("mates") or [], "interferences": [], "total": {"count": 0, "volume_cm3": 0, "mass_g": 0, "centroid": [0, 0, 0], "bbox": {"min": [0, 0, 0], "max": [0, 0, 0]}}, "ok": True, "bom": []}
    data["saved"] = cfg
    # 可添加的项目列表
    rows = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc()).all()
    data["projects"] = [{"id": r.id, "name": r.name, "version": r.current_version, "category": r.category} for r in rows if r.id != p.id]
    return data


class AssemblyIn(BaseModel):
    items: list[dict] = Field(default_factory=list)
    mates: list[dict] = Field(default_factory=list)
    check: bool = True


@router.put("/projects/{pid}/assembly")
def assembly_put(pid: str, data: AssemblyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if len(data.items) > 40:
        raise HTTPException(status_code=400, detail="装配零件数量不能超过 40")
    cfg = {"items": data.items or [], "mates": data.mates or []}
    out = _assembly_payload(cfg["items"], cfg["mates"], db, user, check=data.check)
    # 去掉内部字段后保存
    clean_items = [{k: v for k, v in it.items() if not k.startswith("_") and k not in ("volume_cm3", "area_cm2", "mass_g", "centroid", "bbox", "ref_name", "feats", "center")}
                   for it in out["items"]]
    set_setting(db, p.id, "assembly", {"items": clean_items, "mates": cfg["mates"]})
    out["saved"] = {"items": clean_items, "mates": cfg["mates"]}
    return out


class ExplodeIn(BaseModel):
    factor: float = 1.0


@router.post("/projects/{pid}/assembly/explode")
def assembly_explode(pid: str, data: ExplodeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    items = [dict(it) for it in (cfg.get("items") or [])]
    if not items:
        raise HTTPException(status_code=400, detail="装配为空")
    geo = _assembly_geometry(db, user, items)
    cs = [it["_props"]["centroid"] for it in geo]
    cx = sum(c[0] for c in cs) / len(cs)
    cy = sum(c[1] for c in cs) / len(cs)
    cz = sum(c[2] for c in cs) / len(cs)
    factor = max(-1.0, min(5.0, float(data.factor or 1.0)))
    for it, c in zip(items, cs):
        dx, dy, dz = c[0] - cx, c[1] - cy, c[2] - cz
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < 1e-6:
            continue
        k = factor * (d + 30.0) / d
        it["x"] = float(it.get("x", 0) or 0) + dx * k
        it["y"] = float(it.get("y", 0) or 0) + dy * k
        it["z"] = float(it.get("z", 0) or 0) + dz * k
    cfg["items"] = items
    set_setting(db, p.id, "assembly", cfg)
    out = _assembly_payload(items, cfg.get("mates") or [], db, user, check=False)
    out["saved"] = cfg
    return out


@router.post("/projects/{pid}/assembly/mates/apply")
def assembly_apply_mates(pid: str, data: AssemblyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    items = data.items or cfg.get("items") or []
    mates = data.mates if data.mates is not None else (cfg.get("mates") or [])
    # 面级配合需要模型局部特征与旋转中心：统一从当前版本重新提取，避免信任前端传入的特征列表
    try:
        geo = _assembly_geometry(db, user, items)
    except HTTPException:
        geo = None
    if geo:
        src_items = []
        for it in geo:
            d = {k: v for k, v in it.items() if not k.startswith("_")}
            d["feats"] = it.get("_feats") or []
            d["center"] = it.get("_center") or [0, 0, 0]
            src_items.append(d)
    else:
        src_items = items
    try:
        new_items = assembly.apply_mates(src_items, mates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    new_items = [{k: v for k, v in it.items() if k not in ("feats", "center")} for it in new_items]
    cfg["items"] = new_items
    cfg["mates"] = mates
    set_setting(db, p.id, "assembly", cfg)
    out = _assembly_payload(new_items, mates, db, user)
    out["saved"] = cfg
    return out


@router.post("/projects/{pid}/assembly/preview")
def assembly_preview(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    cfg = get_setting(db, p.id, "assembly", {"items": [], "mates": []}) or {"items": [], "mates": []}
    geo = _assembly_geometry(db, user, [it for it in (cfg.get("items") or []) if it.get("visible", True)])
    if not geo:
        raise HTTPException(status_code=400, detail="装配中没有可预览的零件")
    tris = [it["_tris"] for it in geo]
    import numpy as np
    allt = np.concatenate(tris, axis=0)
    pdir = project_dir(p.id)
    path = pdir / "assembly_preview.stl"
    path.write_bytes(mesh_adv.write_stl_bytes(allt, b"Owl-cad assembly preview"))
    tok = int(time.time() * 1000)
    return {"ok": True, "stl_url": "/api/projects/%s/assembly/preview.stl?v=%d" % (p.id, tok),
            "token": tok, "triangles": int(len(allt)), "total": _assembly_payload(cfg.get("items") or [], cfg.get("mates") or [], db, user, check=False)["total"]}


@router.get("/projects/{pid}/assembly/preview.stl")
def assembly_preview_stl(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    path = project_dir(p.id) / "assembly_preview.stl"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="还没有装配预览")
    return FileResponse(str(path), media_type="model/stl", headers={"Cache-Control": "no-store"})


# ═══════════════════════════ ⑥ 2D 工程图编辑 ═══════════════════════════

def _invalidate_drawing(pid: str, version: int):
    d = version_dir(pid, version)
    for nm in ("drawing.svg", "drawing.svg.name", "drawing.dxf", "drawing.dxf.name", "drawing.pdf"):
        try:
            (d / nm).unlink()
        except OSError:
            pass


@router.get("/projects/{pid}/drawing")
def drawing_get(pid: str, version: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver = int(version or p.current_version or 1)
    v = db.query(Version).filter(Version.project_id == p.id, Version.version == ver).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    auto = drawing.auto_spec(meta, p.name)
    cur = load_json(v.spec, None) or load_json(p.spec, None)
    spec = dict(auto)
    if isinstance(cur, dict) and cur.get("overall"):
        spec.update(cur)
        # 产品名始终以项目名为准
        spec["product"] = p.name
    return {"spec": spec, "auto": auto, "version": ver, "product": p.name}


class DrawingSpecIn(BaseModel):
    spec: dict


@router.put("/projects/{pid}/drawing")
def drawing_put(pid: str, data: DrawingSpecIn, version: int | None = None,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver = int(version or p.current_version or 1)
    v = db.query(Version).filter(Version.project_id == p.id, Version.version == ver).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    auto = drawing.auto_spec(meta, p.name)
    spec = dict(auto)
    src = data.spec or {}
    for k in ("product", "sheetTitle", "sheetPill", "docNo"):
        if isinstance(src.get(k), str):
            spec[k] = src[k].strip()[:160]
    spec["product"] = p.name
    ov = src.get("overall") or {}
    if isinstance(ov, dict):
        overall = dict(auto.get("overall") or {})
        for k in ("length", "width", "height"):
            try:
                fv = float(ov.get(k))
                if math.isfinite(fv) and fv >= 0:
                    overall[k] = round(fv, 2)
            except (TypeError, ValueError):
                pass
        spec["overall"] = overall
    if isinstance(src.get("callouts"), list):
        callouts = []
        for co in src["callouts"][:24]:
            if not isinstance(co, dict):
                continue
            c2 = dict(co)
            for k in ("label", "text", "dim", "value"):
                if k in c2 and not isinstance(c2[k], (str, int, float)):
                    c2.pop(k, None)
            callouts.append(c2)
        spec["callouts"] = callouts
    if isinstance(src.get("notes"), list):
        spec["notes"] = [str(x)[:300] for x in src["notes"] if str(x).strip()][:20]
    # 写回当前版本与项目（保留字段类型）
    txt = json.dumps(spec, ensure_ascii=False)
    v.spec = txt
    p.spec = txt
    db.add(v)
    db.add(p)
    db.commit()
    _invalidate_drawing(p.id, ver)
    log_activity(db, user, "drawing", "编辑 2D 工程图：%s（v%d）" % (p.name, ver), pid)
    tok = int(time.time() * 1000)
    base = "/api/projects/%s/versions/%d" % (p.id, ver)
    return {"ok": True, "spec": spec, "version": ver, "token": tok,
            "svg_url": base + "/drawing.svg?v=%d" % tok, "dxf_url": base + "/drawing.dxf?v=%d" % tok,
            "pdf_url": base + "/drawing.pdf?v=%d" % tok}


# ═══════════════════════════ ⑧ 钣金折弯表 ═══════════════════════════

@router.get("/projects/{pid}/sheet")
def sheet_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = get_setting(db, p.id, "sheet", None)
    if not isinstance(tbl, dict) or not tbl.get("thickness"):
        tbl = sheet_adv.table_from_params(p.code or "", params_mod.parse_params(p.code or ""))
    return {"table": tbl, "result": sheet_adv.compute(tbl)}


class SheetIn(BaseModel):
    table: dict


@router.put("/projects/{pid}/sheet")
def sheet_put(pid: str, data: SheetIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = dict(data.table or {})
    if not tbl.get("thickness"):
        tbl = sheet_adv.table_from_params(p.code or "", params_mod.parse_params(p.code or ""))
    set_setting(db, p.id, "sheet", tbl)
    return {"ok": True, "table": tbl, "result": sheet_adv.compute(tbl)}


@router.post("/projects/{pid}/sheet/calc")
def sheet_calc(pid: str, data: SheetIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    tbl = dict(data.table or {})
    return {"ok": True, "result": sheet_adv.compute(tbl)}


@router.get("/projects/{pid}/sheet/export.csv")
def sheet_csv(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    tbl = get_setting(db, p.id, "sheet", None) or sheet_adv.table_from_params(p.code or "", params_mod.parse_params(p.code or ""))
    content = sheet_adv.to_csv(tbl)
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="bend_table.csv"'})


# ═══════════════════════════ ⑨ 网格打印前处理 ═══════════════════════════

def _current_stl(db, p: Project, version: int | None):
    ver = int(version or p.current_version or 1)
    path = version_dir(p.id, ver) / "model.stl"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="该版本没有 STL 模型")
    return ver, path


@router.get("/projects/{pid}/mesh/analyze")
def mesh_analyze(pid: str, version: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, version)
    if path.stat().st_size > 60 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="STL 文件过大（>60MB），暂不支持网格分析")
    tris = mesh_adv.read_stl_bytes(path.read_bytes())
    out = mesh_adv.analyze(tris)
    out["wall"] = mesh_adv.wall_thickness(tris, 120)
    out["support"] = mesh_adv.support_hint(tris)
    out["version"] = ver
    last = get_setting(db, p.id, "mesh", {}) or {}
    out["processed"] = last.get("last") or None
    return out


class MeshProcessIn(BaseModel):
    ops: list[str] = Field(default_factory=lambda: ["repair"])
    simplify_ratio: float = 0.5
    version: int | None = None


@router.post("/projects/{pid}/mesh/process")
def mesh_process(pid: str, data: MeshProcessIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ver, path = _current_stl(db, p, data.version)
    if path.stat().st_size > 60 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="STL 文件过大（>60MB），暂不支持网格处理")
    tris = mesh_adv.read_stl_bytes(path.read_bytes())
    ops = [o for o in (data.ops or []) if o in ("repair", "simplify", "orient", "bed")]
    if not ops:
        raise HTTPException(status_code=400, detail="请至少选择一个处理步骤")
    out_tris, logs = mesh_adv.process(tris, ops, data.simplify_ratio)
    ana = mesh_adv.analyze(out_tris)
    ana["wall"] = mesh_adv.wall_thickness(out_tris, 80)
    ana["support"] = mesh_adv.support_hint(out_tris)
    root = project_dir(p.id) / "mesh"
    root.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    f = root / (tok + ".stl")
    f.write_bytes(mesh_adv.write_stl_bytes(out_tris))
    urls = root.iterdir()
    for old in sorted(root.glob("*.stl"), key=lambda x: x.stat().st_mtime)[:-4]:
        if old.name != f.name:
            try:
                old.unlink()
            except OSError:
                pass
    rec = {"token": tok, "version": ver, "ops": ops, "logs": logs, "before": int(len(tris)), "after": ana["triangles"],
           "stl_url": "/api/projects/%s/mesh/file/%s.stl" % (p.id, tok), "created_at": iso(now_utc())}
    set_setting(db, p.id, "mesh", {"last": rec})
    log_activity(db, user, "mesh", "网格处理：%s（%s）" % (p.name, "+".join(ops)), pid)
    return {"ok": True, "result": ana, "logs": logs, "processed": rec}


@router.get("/projects/{pid}/mesh/file/{token}.stl")
def mesh_file(pid: str, token: str, download: bool = Query(False), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if not re.match(r"^[a-f0-9]{8,32}$", token):
        raise HTTPException(status_code=404, detail="文件不存在")
    path = project_dir(p.id) / "mesh" / (token + ".stl")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    if download:
        return FileResponse(str(path), media_type="model/stl", filename="%s-processed.stl" % p.name)
    return FileResponse(str(path), media_type="model/stl", headers={"Cache-Control": "no-store"})


# ═══════════════════════════ ⑩ 协作：分支 / 评论 / 快照 ═══════════════════════════

def _ensure_main(db, user, p: Project) -> Branch:
    b = db.query(Branch).filter(Branch.project_id == p.id, Branch.user_id == user.id, Branch.name == "main").first()
    if b is None:
        b = Branch(user_id=user.id, project_id=p.id, name="main", code=p.code or "", base_code=p.code or "",
                   base_version=p.current_version or 1, note="主分支", is_default=True)
        db.add(b)
        db.commit()
        db.refresh(b)
    return b


def _branch_payload(b: Branch) -> dict:
    return {"id": b.id, "name": b.name, "code": b.code or "", "base_code": b.base_code or "",
            "base_version": b.base_version, "note": b.note or "", "is_default": bool(b.is_default),
            "merged_into": b.merged_into or "", "created_at": iso(b.created_at), "updated_at": iso(b.updated_at),
            "lines": len((b.code or "").splitlines())}


@router.get("/projects/{pid}/branches")
def branches_list(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _ensure_main(db, user, p)
    rows = db.query(Branch).filter(Branch.project_id == p.id, Branch.user_id == user.id).order_by(Branch.is_default.desc(), Branch.id.asc()).all()
    return {"branches": [_branch_payload(b) for b in rows], "current_code_lines": len((p.code or "").splitlines())}


class BranchIn(BaseModel):
    name: str = ""
    note: str = ""
    from_version: int | None = None


@router.post("/projects/{pid}/branches")
def branch_create(pid: str, data: BranchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _ensure_main(db, user, p)
    name = (data.name or "").strip()[:60]
    if not name or not re.match(r"^[A-Za-z0-9_\-\u4e00-\u9fa5.]+$", name):
        raise HTTPException(status_code=400, detail="分支名不合法（仅字母数字、下划线、短横线、中文）")
    if db.query(Branch).filter(Branch.project_id == p.id, Branch.name == name).first():
        raise HTTPException(status_code=400, detail="同名分支已存在")
    code = p.code or ""
    base_ver = p.current_version or 1
    if data.from_version:
        v = db.query(Version).filter(Version.project_id == p.id, Version.version == int(data.from_version)).first()
        if v is None:
            raise HTTPException(status_code=404, detail="起始版本不存在")
        code = v.code or ""
        base_ver = v.version
    b = Branch(user_id=user.id, project_id=p.id, name=name, code=code, base_code=code, base_version=base_ver,
               note=(data.note or "")[:300])
    db.add(b)
    db.commit()
    db.refresh(b)
    log_activity(db, user, "branch", "创建分支：%s / %s" % (p.name, name), pid)
    return {"ok": True, "branch": _branch_payload(b), "branches": [_branch_payload(x) for x in db.query(Branch).filter(Branch.project_id == p.id, Branch.user_id == user.id).order_by(Branch.is_default.desc(), Branch.id.asc()).all()]}


class BranchCommitIn(BaseModel):
    code: str | None = None
    note: str = ""
    preview: bool = False


@router.post("/projects/{pid}/branches/{bid}/commit")
def branch_commit(pid: str, bid: int, data: BranchCommitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    b = db.query(Branch).filter(Branch.id == bid, Branch.project_id == p.id, Branch.user_id == user.id).first()
    if b is None:
        raise HTTPException(status_code=404, detail="分支不存在")
    code = data.code if data.code is not None else (p.code or "")
    _validate_code(code)
    if data.preview:
        return {"ok": True, "code": code, "preview": _make_preview(p, code)}
    # 分支提交只校验可运行并写入分支，不创建项目版本、不影响主代码
    root = project_dir(p.id) / "branches"
    root.mkdir(parents=True, exist_ok=True)
    out = root / ("b%d_%s" % (b.id, new_id()[:8]))
    meta, err = run_to_dir(code, out)
    if err or not meta:
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        loc = script_edit.locate_error(code, err or "")
        msg = short_error(err or "运行失败")
        if loc.get("feature"):
            msg += "（第 %s 行 · %s）" % (loc["feature"]["line"], loc["feature"]["call"])
        raise HTTPException(status_code=400, detail="分支构建失败：%s" % msg)
    shutil.rmtree(out, ignore_errors=True)
    b.code = code
    b.updated_at = now_utc()
    b.merged_into = ""
    db.add(b)
    db.commit()
    note = (data.note or "").strip()
    log_activity(db, user, "branch", "提交分支：%s / %s" % (p.name, b.name), pid)
    return {"ok": True, "changed": True, "branch": _branch_payload(b), "code": code,
            "features": script_edit.feature_list(code), "variables": script_edit.variables(code),
            "preview": {"meta": _brief(meta)},
            "reply": "已提交到分支 %s（主代码未变）" % b.name + ("：%s" % note if note else "")}


@router.post("/projects/{pid}/branches/{bid}/checkout")
def branch_checkout(pid: str, bid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    b = db.query(Branch).filter(Branch.id == bid, Branch.project_id == p.id, Branch.user_id == user.id).first()
    if b is None:
        raise HTTPException(status_code=404, detail="分支不存在")
    if (b.code or "").strip() == (p.code or "").strip():
        return {"ok": True, "changed": False, "reply": "当前已是分支 %s 的内容" % b.name, "branch": _branch_payload(b),
                "code": p.code or ""}
    v = _commit_code(db, p, b.code or "", "检出分支：%s" % b.name, "branch")
    log_activity(db, user, "branch", "检出分支：%s / %s（v%d）" % (p.name, b.name, v.version), pid)
    return _result_project(db, p, v, {"branch": _branch_payload(b), "reply": "已检出分支 %s → v%d" % (b.name, v.version)})


def _diff_edits(base: list[str], other: list[str]):
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    return [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def _merge3(base: list[str], ours: list[str], theirs: list[str], strategy: str = "auto"):
    """行级三方合并；返回 (lines, conflicts)。conflicts 为 [(base_range, ours_lines, theirs_lines)]。"""
    if ours == base:
        return list(theirs), []
    if theirs == base or ours == theirs:
        return list(ours), []
    ed_ours = _diff_edits(base, ours)
    ed_theirs = _diff_edits(base, theirs)

    def overlap(a, b):
        a1, a2, _ = a
        b1, b2, _ = b
        if a1 == a2 and b1 == b2:
            return a1 == b1
        if a1 == a2:
            return b1 <= a1 <= b2
        if b1 == b2:
            return a1 <= b1 <= a2
        return max(a1, b1) < min(a2, b2)

    conflicts = []
    for ea in ed_ours:
        for eb in ed_theirs:
            if overlap(ea, eb) and ea[2] != eb[2]:
                conflicts.append({"base_start": min(ea[0], eb[0]), "base_end": max(ea[1], eb[1]),
                                  "ours": ea[2], "theirs": eb[2]})
    if conflicts:
        if strategy == "auto":
            return None, conflicts
        # 有冲突时按策略：保留非冲突变更 + 冲突取 ours/theirs
    events = {}
    for e in ed_ours:
        events.setdefault(e[0], []).append(("ours", e))
    for e in ed_theirs:
        events.setdefault(e[0], []).append(("theirs", e))
    out: list[str] = []
    i = 0
    n = len(base)
    # 统一成更新区间
    all_edits = [("ours", e) for e in ed_ours] + [("theirs", e) for e in ed_theirs]
    all_edits.sort(key=lambda t: (t[1][0], t[1][1]))
    idx = 0
    while idx < len(all_edits):
        side, (s, e, rep) = all_edits[idx]
        # 收集与当前重叠的所有 edit
        group = [(side, (s, e, rep))]
        j = idx + 1
        gs, ge = s, e
        while j < len(all_edits):
            s2 = all_edits[j][1]
            if overlap((gs, ge, []), s2) or (s2[0] == ge and (s2[0] == s2[1] or gs == ge)):
                if s2[0] == s2[1] and gs == ge and s2[0] == gs:
                    pass
                else:
                    group.append(all_edits[j])
                    gs, ge = min(gs, s2[0]), max(ge, s2[1])
                    j += 1
                    continue
            break
        # 输出 base[i:gs]
        out.extend(base[i:gs])
        reps_o = [g[1][2] for g in group if g[0] == "ours"]
        reps_t = [g[1][2] for g in group if g[0] == "theirs"]
        ro = [x for r in reps_o for x in r]
        rt = [x for r in reps_t for x in r]
        if ro and rt and ro != rt:
            out.extend(ro if strategy == "ours" else rt)
        elif ro:
            out.extend(ro)
        else:
            out.extend(rt)
        i = ge
        idx = j
    out.extend(base[i:])
    return out, []


class MergeIn(BaseModel):
    strategy: str = "auto"  # auto | ours | theirs
    note: str = ""


@router.post("/projects/{pid}/branches/{bid}/merge")
def branch_merge(pid: str, bid: int, data: MergeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    b = db.query(Branch).filter(Branch.id == bid, Branch.project_id == p.id, Branch.user_id == user.id).first()
    if b is None:
        raise HTTPException(status_code=404, detail="分支不存在")
    if b.is_default:
        raise HTTPException(status_code=400, detail="不能把主分支合并到自身")
    base = (b.base_code or "").splitlines()
    ours = (p.code or "").splitlines()
    theirs = (b.code or "").splitlines()
    strategy = data.strategy if data.strategy in ("auto", "ours", "theirs") else "auto"
    lines, conflicts = _merge3(base, ours, theirs, strategy)
    if lines is None:
        return JSONResponse(status_code=409, content={"detail": "合并存在冲突，请选择保留当前版本或分支版本", "conflicts": conflicts, "branch_id": b.id})
    code = "\n".join(lines).rstrip("\n") + "\n"
    _validate_code(code)
    if code.strip() == (p.code or "").strip():
        b.merged_into = "main"
        db.add(b)
        db.commit()
        return {"ok": True, "changed": False, "reply": "合并没有产生代码变化", "branch": _branch_payload(b),
                "code": p.code or ""}
    note = (data.note or "").strip() or ("合并分支 %s" % b.name)
    v = _commit_code(db, p, code, note, "merge")
    b.merged_into = "main"
    b.updated_at = now_utc()
    # 合并后分支基线更新为合并结果
    b.base_code = code
    db.add(b)
    db.commit()
    log_activity(db, user, "branch", "合并分支：%s / %s（v%d）" % (p.name, b.name, v.version), pid)
    return _result_project(db, p, v, {"branch": _branch_payload(b), "reply": "已合并分支 %s → v%d" % (b.name, v.version)})


@router.delete("/projects/{pid}/branches/{bid}")
def branch_delete(pid: str, bid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    b = db.query(Branch).filter(Branch.id == bid, Branch.project_id == p.id, Branch.user_id == user.id).first()
    if b is None:
        raise HTTPException(status_code=404, detail="分支不存在")
    if b.is_default:
        raise HTTPException(status_code=400, detail="主分支不能删除")
    db.delete(b)
    db.commit()
    return {"ok": True}


@router.get("/projects/{pid}/comments")
def comments_list(pid: str, version: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    q = db.query(Comment).filter(Comment.project_id == p.id)
    if version is not None:
        q = q.filter(Comment.version == int(version))
    rows = q.order_by(Comment.id.asc()).all()
    return {"comments": [{"id": c.id, "version": c.version, "body": c.body, "resolved": bool(c.resolved), "line": c.line,
                          "author": user.username, "created_at": iso(c.created_at)} for c in rows]}


class CommentIn(BaseModel):
    body: str
    version: int | None = 0
    line: int = 0


@router.post("/projects/{pid}/comments")
def comment_add(pid: str, data: CommentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    body = (data.body or "").strip()
    if not body:
        raise HTTPException(status_code=400, detail="评论不能为空")
    c = Comment(user_id=user.id, project_id=p.id, version=int(data.version or 0), body=body[:2000], line=int(data.line or 0))
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"ok": True, "comment": {"id": c.id, "version": c.version, "body": c.body, "resolved": False, "line": c.line,
                                    "author": user.username, "created_at": iso(c.created_at)}}


class CommentPatchIn(BaseModel):
    resolved: bool | None = None
    body: str | None = None


@router.patch("/comments/{cid}")
def comment_patch(cid: int, data: CommentPatchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Comment).filter(Comment.id == cid, Comment.user_id == user.id).first()
    if c is None:
        raise HTTPException(status_code=404, detail="评论不存在")
    if data.resolved is not None:
        c.resolved = bool(data.resolved)
    if data.body is not None and data.body.strip():
        c.body = data.body.strip()[:2000]
    db.commit()
    return {"ok": True, "comment": {"id": c.id, "version": c.version, "body": c.body, "resolved": bool(c.resolved), "line": c.line,
                                    "author": user.username, "created_at": iso(c.created_at)}}


@router.delete("/comments/{cid}")
def comment_delete(cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Comment).filter(Comment.id == cid, Comment.user_id == user.id).first()
    if c is None:
        raise HTTPException(status_code=404, detail="评论不存在")
    db.delete(c)
    db.commit()
    return {"ok": True}


@router.get("/projects/{pid}/snapshots")
def snapshots_list(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    return {"snapshots": get_setting(db, p.id, "snapshots", []) or []}


class SnapshotIn(BaseModel):
    name: str
    note: str = ""
    version: int | None = None


@router.post("/projects/{pid}/snapshots")
def snapshot_create(pid: str, data: SnapshotIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    name = (data.name or "").strip()[:80]
    if not name:
        raise HTTPException(status_code=400, detail="快照名称不能为空")
    ver = int(data.version or p.current_version or 1)
    v = db.query(Version).filter(Version.project_id == p.id, Version.version == ver).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    code = v.code or ""
    snaps = get_setting(db, p.id, "snapshots", []) or []
    snap = {"id": new_id()[:12], "name": name, "note": (data.note or "")[:300], "version": ver, "code": code,
            "created_at": iso(now_utc()), "lines": len(code.splitlines())}
    snaps = [snap] + [s for s in snaps if s.get("name") != name][:24]
    set_setting(db, p.id, "snapshots", snaps)
    log_activity(db, user, "snapshot", "命名快照：%s / %s（v%d）" % (p.name, name, ver), pid)
    return {"ok": True, "snapshot": snap, "snapshots": snaps}


@router.post("/projects/{pid}/snapshots/{sid}/restore")
def snapshot_restore(pid: str, sid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    snaps = get_setting(db, p.id, "snapshots", []) or []
    snap = next((s for s in snaps if s.get("id") == sid), None)
    if snap is None:
        raise HTTPException(status_code=404, detail="快照不存在")
    v = _commit_code(db, p, snap.get("code") or "", "恢复快照：%s" % snap.get("name"), "snapshot")
    log_activity(db, user, "snapshot", "恢复快照：%s / %s（v%d）" % (p.name, snap.get("name"), v.version), pid)
    return _result_project(db, p, v, {"reply": "已恢复快照 %s → v%d" % (snap.get("name"), v.version)})


@router.delete("/projects/{pid}/snapshots/{sid}")
def snapshot_delete(pid: str, sid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    snaps = get_setting(db, p.id, "snapshots", []) or []
    set_setting(db, p.id, "snapshots", [s for s in snaps if s.get("id") != sid])
    return {"ok": True}


# ═══════════════════════════ ⑪ AI 增强：预览 / 应用 ═══════════════════════════

class AiPreviewIn(BaseModel):
    message: str
    context: str = ""
    selected: list[dict] = Field(default_factory=list)


def _context_text(context: str, selected: list[dict]) -> str:
    parts = []
    if context and context.strip():
        parts.append("【界面上下文】" + context.strip()[:1500])
    if selected:
        lines = []
        for s in selected[:8]:
            try:
                if isinstance(s, dict):
                    t = s.get("type") or s.get("kind") or ""
                    c = s.get("center") or []
                    cs = "(%.1f, %.1f, %.1f)" % (float(c[0]), float(c[1]), float(c[2])) if len(c) >= 3 else ""
                    lines.append("- %s %s %s" % (s.get("kind", ""), t, cs))
            except Exception:  # noqa: BLE001
                continue
        if lines:
            parts.append("【用户当前在 3D 视图中选中的元素】\n" + "\n".join(lines))
    if not parts:
        return ""
    return "\n\n" + "\n\n".join(parts) + "\n请结合以上上下文理解用户意图。\n"


@router.post("/projects/{pid}/ai/preview")
def ai_preview(pid: str, data: AiPreviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """AI 修改预览：只生成代码与差异，不创建版本。"""
    p = get_owned(db, user, pid)
    msg = (data.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="消息不能为空")
    full = msg + _context_text(data.context, data.selected)
    root = project_dir(p.id) / "previews"
    root.mkdir(parents=True, exist_ok=True)
    tok = new_id()
    out = root / tok
    cat = p.category
    try:
        res = generate_model(full, p.code or "", category=cat, out_dir=out, template_id=p.template_id or "",
                             template_params=p.template_params or "{}")
    except Exception as e:  # noqa: BLE001
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        return {"ok": False, "kind": "error", "reply": "生成失败：%s" % short_error(str(e)), "error": str(e)}
    if res.get("kind") != "ok":
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        return {"ok": False, "kind": res.get("kind"), "reply": res.get("reply") or "没有生成修改", "error": res.get("error")}
    code = res["code"]
    diff = list(difflib.unified_diff((p.code or "").splitlines(), code.splitlines(), fromfile="当前", tofile="AI 建议", lineterm="", n=2))
    (out / "meta.json").write_text(json.dumps(res["meta"], ensure_ascii=False), encoding="utf-8")
    base = "/api/projects/%s/previews/%s" % (p.id, tok)
    return {"ok": True, "kind": "ok", "reply": res.get("reply") or "", "code": code,
            "diff": diff[:800], "diff_truncated": len(diff) > 800, "meta": _brief(res["meta"]),
            "preview": {"token": tok, "stl_url": base + "/model.stl", "step_url": base + "/model.step", "meta": _brief(res["meta"])}}


# ═══════════════════════════ ⑫ 外观 / 材料覆盖 ═══════════════════════════

_DEFAULT_APPEARANCE = {"material": "pla", "process": "fdm", "color": "#9fc3f0", "metalness": 0.35, "roughness": 0.4,
                       "opacity": 1.0, "infill": 25}


@router.get("/projects/{pid}/appearance")
def appearance_get(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ap = dict(_DEFAULT_APPEARANCE)
    saved = get_setting(db, p.id, "appearance", {}) or {}
    if isinstance(saved, dict):
        ap.update({k: v for k, v in saved.items() if k in ap or k in ("note",)})
    return {"appearance": ap, "materials": materials.material_list(), "processes": materials.process_list()}


class AppearanceIn(BaseModel):
    material: str | None = None
    process: str | None = None
    color: str | None = None
    metalness: float | None = None
    roughness: float | None = None
    opacity: float | None = None
    infill: int | None = None


@router.put("/projects/{pid}/appearance")
def appearance_put(pid: str, data: AppearanceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    ap = dict(_DEFAULT_APPEARANCE)
    saved = get_setting(db, p.id, "appearance", {}) or {}
    if isinstance(saved, dict):
        ap.update({k: v for k, v in saved.items() if k in ap})
    mat_keys = {m["key"] for m in materials.material_list()}
    proc_keys = {x["key"] for x in materials.process_list()}
    if data.material:
        if data.material not in mat_keys:
            raise HTTPException(status_code=400, detail="未知材料")
        ap["material"] = data.material
    if data.process:
        if data.process not in proc_keys:
            raise HTTPException(status_code=400, detail="未知工艺")
        ap["process"] = data.process
    if data.color:
        if not re.match(r"^#[0-9a-fA-F]{6}$", data.color):
            raise HTTPException(status_code=400, detail="颜色格式应为 #RRGGBB")
        ap["color"] = data.color.lower()
    if data.metalness is not None:
        ap["metalness"] = round(max(0.0, min(1.0, float(data.metalness))), 2)
    if data.roughness is not None:
        ap["roughness"] = round(max(0.02, min(1.0, float(data.roughness))), 2)
    if data.opacity is not None:
        ap["opacity"] = round(max(0.15, min(1.0, float(data.opacity))), 2)
    if data.infill is not None:
        ap["infill"] = int(max(5, min(100, int(data.infill))))
    set_setting(db, p.id, "appearance", ap)
    log_activity(db, user, "appearance", "外观/材料覆盖：%s（%s / %s）" % (p.name, ap["material"], ap["color"]), pid)
    return {"ok": True, "appearance": ap}
