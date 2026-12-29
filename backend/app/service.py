# -*- coding: utf-8 -*-
"""路由共用：项目/版本/概念的查询、序列化与文件目录。"""
import json
import shutil
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import config
from .categories import CATEGORIES, DEFAULT_CATEGORY, get_category
from .models import Concept, Message, Project, User, Version


def load_json(s, default=None):
    if isinstance(s, (dict, list)):
        return s
    try:
        v = json.loads(s) if s else default
    except (TypeError, ValueError):
        return default
    return v if v is not None else default


def log_activity(db: Session, user, kind: str, text: str, project_id: str = ""):
    """记录操作日志（失败不影响主流程）。"""
    try:
        from .models import Activity

        uid = getattr(user, "id", 0) or 0
        db.add(Activity(user_id=uid, project_id=project_id or "",
                        kind=kind or "", text=(text or "")[:380]))
        db.commit()
        try:
            from . import webhooks

            webhooks.dispatch(db, uid, kind or "", text or "", project_id or "")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass


def activity_payload(a):
    from .models import User

    return {"id": a.id, "user_id": a.user_id, "project_id": a.project_id or "", "kind": a.kind or "",
            "text": a.text or "", "created_at": iso(a.created_at)}


def iso(dt):
    if not isinstance(dt, datetime):
        return ""
    return dt.isoformat() + ("" if dt.tzinfo else "Z")


def project_dir(pid: str) -> Path:
    return config.FILES_DIR / pid


def version_dir(pid: str, version: int) -> Path:
    return config.FILES_DIR / pid / "versions" / ("v%d" % int(version))


def concept_dir(pid: str, uid: str) -> Path:
    return config.FILES_DIR / pid / "concepts" / uid


def remove_project_files(pid: str):
    shutil.rmtree(project_dir(pid), ignore_errors=True)


def get_owned(db: Session, user: User, pid: str) -> Project:
    p = db.get(Project, pid)
    if p is None or p.user_id != user.id:
        raise HTTPException(status_code=404, detail="项目不存在")
    return p


def next_version(db: Session, project: Project) -> int:
    vmax = db.query(Version.version).filter(Version.project_id == project.id).order_by(Version.version.desc()).first()
    cur = vmax[0] if vmax else 0
    return max(int(cur or 0), int(project.current_version or 0)) + 1


def version_files(pid: str, version: int) -> dict:
    d = version_dir(pid, version)
    return {
        "stl": (d / "model.stl").is_file(),
        "step": (d / "model.step").is_file(),
        "dxf": (d / "flat.dxf").is_file(),
        "flat_svg": (d / "flat.svg").is_file(),
        "drawing": (d / "drawing.json").is_file(),
    }


def version_payload(pid: str, v: Version):
    files = version_files(pid, v.version)
    return {
        "version": v.version,
        "note": v.note or "",
        "source": v.source or "chat",
        "concept_id": v.concept_id or 0,
        "created_at": iso(v.created_at),
        "meta": load_json(v.meta, {}),
        "files": files,
        "stl_url": "/api/projects/%s/versions/%d/model.stl" % (pid, v.version),
        "step_url": ("/api/projects/%s/versions/%d/model.step" % (pid, v.version)) if files["step"] else None,
        "dxf_url": ("/api/projects/%s/versions/%d/flat.dxf" % (pid, v.version)) if files["dxf"] else None,
        "flat_svg_url": ("/api/projects/%s/versions/%d/flat.svg" % (pid, v.version)) if files["flat_svg"] else None,
        "drawing_url": ("/api/projects/%s/versions/%d/drawing.svg" % (pid, v.version)) if files["drawing"] else None,
        "drawing_dxf_url": ("/api/projects/%s/versions/%d/drawing.dxf" % (pid, v.version)) if files["drawing"] else None,
        "pdf_url": ("/api/projects/%s/versions/%d/drawing.pdf" % (pid, v.version)) if files["drawing"] else None,
        "threemf_url": ("/api/projects/%s/versions/%d/model.3mf" % (pid, v.version)) if files["stl"] else None,
        "bom_url": ("/api/projects/%s/versions/%d/bom.csv" % (pid, v.version)) if files["stl"] else None,
        "quote_csv_url": ("/api/projects/%s/versions/%d/quote.csv" % (pid, v.version)) if files["stl"] else None,
        "quote_pdf_url": ("/api/projects/%s/versions/%d/quote.pdf" % (pid, v.version)) if files["stl"] else None,
        "package_url": ("/api/projects/%s/versions/%d/package.zip" % (pid, v.version)) if files["stl"] else None,
    }


def concept_payload(pid: str, c: Concept):
    has_stl = (concept_dir(pid, c.uid) / "model.stl").is_file()
    return {
        "id": c.id,
        "reply": c.reply or "",
        "spec": load_json(c.spec, {}),
        "code": c.code or "",
        "status": c.status,
        "version": c.version or 0,
        "base_version": c.base_version or 0,
        "created_at": iso(c.created_at),
        "stl_url": ("/api/projects/%s/concepts/%d/model.stl" % (pid, c.id)) if has_stl else None,
    }


def message_payload(m: Message):
    return {"id": m.id, "role": m.role, "content": m.content, "kind": m.kind, "ref_id": m.ref_id,
            "created_at": iso(m.created_at)}


def category_public(key: str):
    c = get_category(key)
    return {
        "key": key,
        "name": c["name"], "icon": c["icon"], "color": c["color"], "desc": c["desc"],
        "welcome": c["welcome"], "placeholder": c["placeholder"], "chips": c["chips"], "note": c["note"],
        "supports_concept": c["supports_concept"], "concept_hint": c.get("concept_hint", ""),
    }


def project_summary(p: Project):
    cat = get_category(p.category)
    meta = load_json(p.meta, {}) or {}
    vdir = version_dir(p.id, p.current_version or 0)
    return {
        "id": p.id,
        "name": p.name,
        "category": p.category,
        "category_name": cat["name"],
        "category_color": cat["color"],
        "category_icon": cat["icon"],
        "description": p.description or "",
        "current_version": p.current_version or 0,
        "template_id": p.template_id or "",
        "bbox": meta.get("bbox"),
        "volume": meta.get("volume"),
        "has_flat": (vdir / "flat.dxf").is_file() or (vdir / "flat.svg").is_file(),
        "has_stl": (vdir / "model.stl").is_file(),
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
    }


def project_detail(db: Session, p: Project):
    cat_key = p.category if p.category in CATEGORIES else DEFAULT_CATEGORY
    versions = db.query(Version).filter(Version.project_id == p.id).order_by(Version.version.asc()).all()
    messages = db.query(Message).filter(Message.project_id == p.id).order_by(Message.id.asc()).all()
    concepts = db.query(Concept).filter(Concept.project_id == p.id).order_by(Concept.id.asc()).all()
    out = project_summary(p)
    out.update({
        "category_info": category_public(cat_key),
        "code": p.code or "",
        "meta": load_json(p.meta, {}),
        "spec": load_json(p.spec, {}),
        "template_params": load_json(p.template_params, {}),
        "messages": [message_payload(m) for m in messages],
        "versions": [version_payload(p.id, v) for v in versions],
        "concepts": [concept_payload(p.id, c) for c in concepts],
    })
    cur = [v for v in out["versions"] if v["version"] == p.current_version]
    out["current"] = cur[0] if cur else (out["versions"][-1] if out["versions"] else None)
    return out
