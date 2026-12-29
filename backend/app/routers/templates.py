# -*- coding: utf-8 -*-
"""参数化模板库：列表 / 详情 / 按参数生成脚本。"""
from fastapi import APIRouter, Depends, HTTPException

from ..categories import get_category
from ..models import User
from ..schemas import TemplateParamsIn
from ..security import get_current_user
from ..templates import build_template, get_template, list_templates, template_summary

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("")
def templates_list(category: str = "", user: User = Depends(get_current_user)):
    items = list_templates(category.strip() or None)
    groups = []
    seen = {}
    for t in items:
        cname = get_category(t["category"])["name"]
        if cname not in seen:
            seen[cname] = {"name": cname, "category": t["category"], "items": []}
            groups.append(seen[cname])
        seen[cname]["items"].append(t)
    return {"templates": items, "groups": groups}


@router.get("/{tid}")
def template_detail(tid: str, user: User = Depends(get_current_user)):
    t = get_template(tid)
    if t is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    built = build_template(tid, {})
    out = template_summary(t)
    out["category_name"] = get_category(t["category"])["name"]
    out["category_color"] = get_category(t["category"])["color"]
    if built:
        out["code"], out["params"], out["name"], out["desc"] = built
    return out


@router.post("/{tid}/build")
def template_build(tid: str, data: TemplateParamsIn, user: User = Depends(get_current_user)):
    built = build_template(tid, data.params or {})
    if built is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    code, params, name, desc = built
    return {"template_id": tid, "name": name, "desc": desc, "params": params, "code": code}
