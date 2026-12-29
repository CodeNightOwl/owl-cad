# -*- coding: utf-8 -*-
"""用户自定义模板：把项目脚本中的顶层常量作为参数，支持按参数重建。"""
from __future__ import annotations

import math

from . import params as params_mod
from .models import UserTemplate
from .service import iso, load_json


def schema_for_code(code: str) -> list[dict]:
    """把脚本顶层数字常量转成模板参数 schema（用于存储）。"""
    out = []
    for p in params_mod.parse_params(code or ""):
        out.append({
            "name": p["name"], "label": p["label"], "value": p["value"], "default": p["value"],
            "kind": p["kind"], "type": "int" if p["kind"] == "int" else "number",
            "unit": p["unit"], "min": p["min"], "max": p["max"], "step": p["step"],
        })
    return out


def user_template_payload(ut: UserTemplate) -> dict:
    schema = load_json(ut.params_schema, []) or []
    for s in schema:
        s.setdefault("default", s.get("value"))
        s.setdefault("type", "int" if s.get("kind") == "int" else "number")
    return {
        "id": "ut_%d" % ut.id,
        "name": ut.name,
        "category": ut.category or "general",
        "group": "我的模板",
        "desc": ut.description or "",
        "params": schema,
        "user": True,
        "created_at": iso(ut.created_at),
    }


def get_user_template(db, user, tid: str) -> UserTemplate | None:
    """按 ut_<id> 查找当前用户的模板；不属于当前用户或不存在返回 None。"""
    if not tid or not str(tid).startswith("ut_"):
        return None
    try:
        uid = int(str(tid)[3:])
    except ValueError:
        return None
    ut = db.get(UserTemplate, uid)
    if ut is None or ut.user_id != user.id:
        return None
    return ut


def clean_params(code: str, raw) -> dict:
    """按脚本中解析出的参数范围清洗输入值，非法值回退默认值。"""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    for p in params_mod.parse_params(code or ""):
        v = raw.get(p["name"], p["value"])
        try:
            fv = float(v)
        except (TypeError, ValueError):
            fv = float(p["value"])
        if not math.isfinite(fv) or fv < float(p["min"]) or fv > float(p["max"]):
            fv = float(p["value"])
        out[p["name"]] = int(round(fv)) if p["kind"] == "int" else round(fv, 4)
    return out


def build_user_template(ut: UserTemplate, raw_params) -> tuple[str, dict, str, str, str]:
    """返回 (code, cleaned_params, name, description, category)。"""
    code = ut.code or ""
    cleaned = clean_params(code, raw_params)
    new_code, _applied, _rejected = params_mod.apply_params(code, cleaned)
    return new_code, cleaned, ut.name, ut.description or "", ut.category or "general"
