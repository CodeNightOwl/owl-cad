# -*- coding: utf-8 -*-
"""AI 生成接口：对话改模型、外观方案、确认生成、版本恢复。"""
import json
import shutil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..categories import CATEGORIES, DEFAULT_CATEGORY
from ..database import get_db
from ..generation import (
    clean_outputs, generate_concept, generate_final_model, generate_model, run_to_dir, short_error,
)
from ..models import Concept, Message, User, Version, new_id
from ..schemas import ChatIn, RestoreIn
from ..security import get_current_user
from ..service import (
    concept_dir, concept_payload, get_owned, log_activity, message_payload, next_version, project_summary, version_dir,
    version_payload,
)

router = APIRouter(prefix="/api/projects", tags=["generate"])


def _add_message(db, pid, role, content, kind="text", ref_id=0):
    m = Message(project_id=pid, role=role, content=content, kind=kind, ref_id=ref_id)
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


def _fresh_version_dir(db, p, nv):
    out = version_dir(p.id, nv)
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    return out


def _save_model_version(db, p, nv, code, meta, note, source="chat", concept_id=0, spec=None):
    meta_json = json.dumps(meta, ensure_ascii=False)
    v = Version(project_id=p.id, version=nv, code=code, meta=meta_json, note=note[:300], source=source,
                concept_id=concept_id, spec=spec if spec is not None else (p.spec or ""))
    db.add(v)
    p.code = code
    p.meta = meta_json
    p.current_version = nv
    db.add(p)
    db.commit()
    db.refresh(v)
    db.refresh(p)
    return v


def _chat_context(context: str, selected) -> str:
    """把界面上下文/选中元素拼到用户消息末尾，帮助模型理解意图。"""
    parts = []
    if context and context.strip():
        parts.append("【界面上下文】" + context.strip()[:1500])
    lines = []
    for s in (selected or [])[:8]:
        if not isinstance(s, dict):
            continue
        try:
            c = s.get("center") or []
            cs = "(%.1f, %.1f, %.1f)" % (float(c[0]), float(c[1]), float(c[2])) if len(c) >= 3 else ""
            lines.append("- %s %s %s" % (s.get("kind", ""), s.get("type", ""), cs))
        except Exception:  # noqa: BLE001
            continue
    if lines:
        parts.append("【用户当前在 3D 视图中选中的元素】\n" + "\n".join(lines))
    if not parts:
        return ""
    return "\n\n" + "\n\n".join(parts) + "\n请结合以上上下文理解用户意图。"


# ────────────────────────────── 对话 ──────────────────────────────
@router.post("/{pid}/chat")
def chat(pid: str, data: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    msg = data.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="消息不能为空")
    mode = data.mode if data.mode in ("auto", "model", "concept") else "auto"
    cat_key = p.category if p.category in CATEGORIES else DEFAULT_CATEGORY
    cat = CATEGORIES[cat_key]
    ctx = _chat_context(data.context, data.selected)
    gen_msg = msg + ctx

    um = _add_message(db, p.id, "user", msg)
    user_msg = message_payload(um)

    if mode == "concept":
        if not cat.get("supports_concept"):
            text = "「%s」分类暂不支持外观方案流程，请直接描述修改要求，我会直接生成 3D 模型。" % cat["name"]
            am = _add_message(db, p.id, "assistant", text, "text")
            return {"kind": "nochange", "reply": text, "changed": False, "version": None,
                    "user_message": user_msg, "assistant_message": message_payload(am), "concept": None}
        return _chat_concept(db, p, gen_msg if ctx else msg, user_msg)

    # ── 直接生成/修改 3D 模型 ──
    nv = next_version(db, p)
    out = _fresh_version_dir(db, p, nv)
    try:
        res = generate_model(gen_msg, p.code, category=cat_key, out_dir=out,
                             template_id=p.template_id or "", template_params=p.template_params or "{}")
    except Exception as e:  # noqa: BLE001
        res = {"kind": "error", "reply": "生成失败：%s" % short_error(str(e)), "error": str(e)}
    kind = res.get("kind")

    if kind == "ok":
        v = _save_model_version(db, p, nv, res["code"], res["meta"], res["reply"], "chat")
        am = _add_message(db, p.id, "assistant", res["reply"], "model", nv)
        log_activity(db, user, "chat", "对话生成：%s v%d（%s）" % (p.name, nv, (res["reply"] or "")[:100]), pid)
        return {"kind": "ok", "reply": res["reply"], "changed": True, "version": version_payload(p.id, v),
                "user_message": user_msg, "assistant_message": message_payload(am), "concept": None,
                "project": project_summary(p)}

    if kind == "reset":
        default_code = cat["code"]
        if (p.code or "").strip() == default_code.strip():
            text = "当前已经是默认的%s示例了。" % cat["name"]
            am = _add_message(db, p.id, "assistant", text, "text")
            return {"kind": "nochange", "reply": text, "changed": False, "version": None,
                    "user_message": user_msg, "assistant_message": message_payload(am), "concept": None}
        meta, err = run_to_dir(default_code, out)
        if meta:
            note = "恢复默认%s示例" % cat["name"]
            v = _save_model_version(db, p, nv, default_code, meta, note, "chat")
            text = res.get("reply") or ("已恢复默认%s示例。" % cat["name"])
            am = _add_message(db, p.id, "assistant", text, "model", nv)
            log_activity(db, user, "chat", "恢复默认示例：%s v%d" % (p.name, nv), pid)
            return {"kind": "reset", "reply": text, "changed": True, "version": version_payload(p.id, v),
                    "user_message": user_msg, "assistant_message": message_payload(am), "concept": None,
                    "project": project_summary(p)}
        text = "恢复默认示例失败：%s" % short_error(err)
        clean_outputs(out)
        shutil.rmtree(out, ignore_errors=True)
        am = _add_message(db, p.id, "assistant", text, "error")
        return {"kind": "error", "reply": text, "changed": False, "version": None,
                "user_message": user_msg, "assistant_message": message_payload(am), "concept": None}

    # nochange / error
    text = res.get("reply") or ("模型没有变化。" if kind == "nochange" else "生成失败。")
    shutil.rmtree(out, ignore_errors=True)
    mkind = "error" if kind == "error" else "text"
    am = _add_message(db, p.id, "assistant", text, mkind)
    return {"kind": kind or "error", "reply": text, "changed": False, "version": None,
            "user_message": user_msg, "assistant_message": message_payload(am), "concept": None}


def _chat_concept(db, p, msg, user_msg):
    cat_key = p.category if p.category in CATEGORIES else DEFAULT_CATEGORY
    pending = (db.query(Concept).filter(Concept.project_id == p.id, Concept.status == "pending")
               .order_by(Concept.id.desc()).first())
    if pending is not None:
        prev = {"mode": "pending", "spec": pending.spec or "{}", "code": pending.code or "",
                "base_version": pending.base_version or 0}
    elif (p.code or "").strip() != CATEGORIES[cat_key]["code"].strip() or (p.spec and p.spec.strip() not in ("", "{}")):
        prev = {"mode": "model", "spec": p.spec or "{}", "code": p.code or "", "base_version": p.current_version or 0}
    else:
        prev = None

    uid = new_id()
    out = concept_dir(p.id, uid)
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    try:
        res = generate_concept(msg, category=cat_key, prev=prev, out_dir=out)
    except Exception as e:  # noqa: BLE001
        res = {"kind": "error", "reply": "外观方案生成失败：%s" % short_error(str(e)), "error": str(e)}

    if res.get("kind") != "ok":
        shutil.rmtree(out, ignore_errors=True)
        text = res.get("reply") or "外观方案生成失败。"
        am = _add_message(db, p.id, "assistant", text, "error" if res.get("kind") == "error" else "text")
        return {"kind": res.get("kind") or "error", "reply": text, "changed": False, "version": None,
                "user_message": user_msg, "assistant_message": message_payload(am), "concept": None}

    # 旧的待确认方案作废
    db.query(Concept).filter(Concept.project_id == p.id, Concept.status == "pending").update({"status": "superseded"})
    c = Concept(
        uid=uid, project_id=p.id, user_message=msg, reply=res["reply"],
        spec=json.dumps(res["spec"], ensure_ascii=False), code=res["code"], status="pending",
        base_version=(prev or {}).get("base_version") or (p.current_version or 0),
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    am = _add_message(db, p.id, "assistant", res["reply"], "concept", c.id)
    return {"kind": "ok", "reply": res["reply"], "changed": False, "version": None,
            "user_message": user_msg, "assistant_message": message_payload(am), "concept": concept_payload(p.id, c)}


# ────────────────────────────── 确认外观方案 → 最终结构模型 ──────────────────────────────
@router.post("/{pid}/concepts/{cid}/confirm")
def confirm_concept(pid: str, cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    c = db.get(Concept, cid)
    if c is None or c.project_id != p.id:
        raise HTTPException(status_code=404, detail="外观方案不存在")
    if c.status != "pending":
        raise HTTPException(status_code=400, detail="该外观方案已确认或已失效，请重新生成外观方案")
    cat_key = p.category if p.category in CATEGORIES else DEFAULT_CATEGORY
    spec = {}
    try:
        spec = json.loads(c.spec or "{}")
    except ValueError:
        spec = {}
    nv = next_version(db, p)
    out = _fresh_version_dir(db, p, nv)
    try:
        res = generate_final_model(spec, c.code or "", prev_model_code=p.code or "", category=cat_key, out_dir=out)
    except Exception as e:  # noqa: BLE001
        res = {"kind": "error", "reply": "结构模型生成失败：%s" % short_error(str(e)), "error": str(e)}

    if res.get("kind") != "ok":
        shutil.rmtree(out, ignore_errors=True)
        text = res.get("reply") or "结构模型生成失败。"
        am = _add_message(db, p.id, "assistant", text, "error")
        return {"kind": res.get("kind") or "error", "reply": text, "changed": False, "version": None,
                "assistant_message": message_payload(am), "concept": concept_payload(p.id, c)}

    p.spec = json.dumps(spec, ensure_ascii=False)
    v = _save_model_version(db, p, nv, res["code"], res["meta"], res["reply"], "concept", concept_id=c.id,
                            spec=p.spec)
    c.status = "confirmed"
    c.version = nv
    db.add(c)
    db.commit()
    db.refresh(c)
    am = _add_message(db, p.id, "assistant", res["reply"], "confirm", nv)
    log_activity(db, user, "concept", "确认外观方案并生成结构模型：%s v%d" % (p.name, nv), pid)
    return {"kind": "ok", "reply": res["reply"], "changed": True, "version": version_payload(p.id, v),
            "assistant_message": message_payload(am), "concept": concept_payload(p.id, c), "project": project_summary(p)}


# ────────────────────────────── 版本恢复 ──────────────────────────────
@router.post("/{pid}/restore")
def restore_version(pid: str, data: RestoreIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    v = db.query(Version).filter(Version.project_id == pid, Version.version == data.version).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    if p.current_version == v.version:
        return {"ok": True, "reply": "当前已经是版本 v%d。" % v.version, "changed": False, "version": version_payload(pid, v),
                "project": project_summary(p), "message": None}
    p.code = v.code or ""
    p.meta = v.meta or "{}"
    p.current_version = v.version
    p.spec = v.spec or ""
    db.add(p)
    text = "已恢复到版本 v%d（%s）。" % (v.version, v.note or "历史版本")
    m = Message(project_id=pid, role="assistant", content=text, kind="text", ref_id=v.version)
    db.add(m)
    db.commit()
    db.refresh(p)
    db.refresh(m)
    log_activity(db, user, "restore", "恢复版本：%s → v%d" % (p.name, v.version), pid)
    return {"ok": True, "reply": text, "changed": True, "version": version_payload(pid, v),
            "project": project_summary(p), "message": message_payload(m)}
