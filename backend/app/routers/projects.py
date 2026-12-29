# -*- coding: utf-8 -*-
"""项目：列表 / 新建（默认示例、模板）/ 详情 / 改名 / 删除 / 手动运行脚本。"""
import json
import shutil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..categories import CATEGORIES, DEFAULT_CATEGORY, get_category
from ..database import get_db
from ..generation import clean_outputs, run_to_dir, short_error
from ..models import Message, Project, User, Version, new_id
from ..schemas import CodeRunIn, ProjectCreateIn, ProjectPatchIn, TemplateCreateIn
from ..security import get_current_user
from .. import utemplates
from ..service import (
    get_owned, log_activity, next_version, project_detail, project_dir, project_summary, remove_project_files, version_dir, version_payload,
)
from ..templates import build_template, get_template

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _default_name(cat) -> str:
    return "%s %s" % (cat["name"], datetime.now().strftime("%m-%d %H:%M"))


def _create_project(db, user, name, category, code, note, source, message_kind, message_text,
                    template_id="", template_params=None, description=""):
    cat = get_category(category)
    pid = new_id()
    out = version_dir(pid, 1)
    meta, err = run_to_dir(code, out)
    if err or not meta:
        remove_project_files(pid)
        raise HTTPException(status_code=500, detail="模型生成失败：%s" % short_error(err))
    p = Project(
        id=pid, user_id=user.id, name=(name or "").strip() or _default_name(cat), category=category,
        description=(description or "").strip(), code=code, meta=json.dumps(meta, ensure_ascii=False),
        template_id=template_id or "", template_params=json.dumps(template_params or {}, ensure_ascii=False),
        current_version=1,
    )
    db.add(p)
    db.flush()
    db.add(Version(project_id=pid, version=1, code=code, meta=json.dumps(meta, ensure_ascii=False),
                   note=note, source=source))
    db.add(Message(project_id=pid, role="assistant", content=message_text, kind=message_kind, ref_id=1))
    db.commit()
    db.refresh(p)
    return p


@router.get("")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc(), Project.created_at.desc()).all()
    return {"projects": [project_summary(p) for p in rows]}


@router.post("")
def create_project(data: ProjectCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = data.category if data.category in CATEGORIES else DEFAULT_CATEGORY
    cat = CATEGORIES[key]
    p = _create_project(db, user, data.name, key, cat["code"], cat["note"], "default", "model", cat["note"],
                        description=data.description)
    log_activity(db, user, "create", "新建项目：%s（%s）" % (p.name, cat["name"]), p.id)
    return project_detail(db, p)


@router.post("/from-template")
def create_from_template(data: TemplateCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.template_id.startswith("ut_"):
        ut = utemplates.get_user_template(db, user, data.template_id)
        if ut is None:
            raise HTTPException(status_code=404, detail="模板不存在")
        code, params, tname, desc, category = utemplates.build_user_template(ut, data.params or {})
        text = "已按我的模板「%s」生成。\n参数：%s" % (tname, json.dumps(params, ensure_ascii=False))
    else:
        built = build_template(data.template_id, data.params or {})
        if built is None:
            raise HTTPException(status_code=404, detail="模板不存在")
        code, params, tname, desc = built
        tpl = get_template(data.template_id)
        category = tpl["category"] if tpl else DEFAULT_CATEGORY
        text = "已按参数化模板「%s」生成：%s\n参数：%s" % (tname, desc, json.dumps(params, ensure_ascii=False))
    p = _create_project(db, user, data.name or tname, category, code, "模板：" + tname, "template", "template", text,
                        template_id=data.template_id, template_params=params)
    log_activity(db, user, "template", "使用模板「%s」创建项目：%s" % (tname, p.name), p.id)
    return project_detail(db, p)


@router.get("/{pid}")
def get_project(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return project_detail(db, get_owned(db, user, pid))


@router.patch("/{pid}")
def patch_project(pid: str, data: ProjectPatchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    if data.name is not None and data.name.strip():
        p.name = data.name.strip()[:120]
    if data.description is not None:
        p.description = data.description.strip()[:4000]
    db.add(p)
    db.commit()
    db.refresh(p)
    return project_detail(db, p)


@router.delete("/{pid}")
def delete_project(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    name = p.name
    db.delete(p)
    db.commit()
    remove_project_files(pid)
    log_activity(db, user, "delete", "删除项目：%s" % name)
    return {"ok": True}


@router.post("/{pid}/run")
def run_manual(pid: str, data: CodeRunIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    code = data.code.strip()
    if not code:
        raise HTTPException(status_code=400, detail="脚本不能为空")
    nv = next_version(db, p)
    out = version_dir(pid, nv)
    meta, err = run_to_dir(code, out)
    if err or not meta:
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        raise HTTPException(status_code=400, detail="脚本执行失败：%s" % short_error(err))
    note = (data.note or "").strip()[:300] or "手动编辑脚本"
    meta_json = json.dumps(meta, ensure_ascii=False)
    v = Version(project_id=pid, version=nv, code=code, meta=meta_json, note=note, source="manual",
                spec=p.spec or "")
    db.add(v)
    p.code = code
    p.meta = meta_json
    p.current_version = nv
    db.add(p)
    db.add(Message(project_id=pid, role="assistant", content="已运行手动修改的脚本并生成版本 v%d（%s）。" % (nv, note),
                   kind="model", ref_id=nv))
    db.commit()
    db.refresh(v)
    db.refresh(p)
    log_activity(db, user, "run", "手动运行脚本：%s v%d（%s）" % (p.name, nv, note), pid)
    return {"ok": True, "version": version_payload(pid, v), "project": project_summary(p)}
