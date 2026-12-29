# -*- coding: utf-8 -*-
"""Webhook：把操作日志事件异步推送到用户配置的外部 URL。

投递格式（POST, application/json）:
  {"event": "activity", "kind": "create", "text": "...", "project_id": "...", "timestamp": "..."}
请求头:
  X-OwlCAD-Event: activity
  X-OwlCAD-Signature: sha256=<hex>   （配置了 secret 时，对原始请求体做 HMAC-SHA256）
"""
import hashlib
import hmac
import json
import logging
import threading
import urllib.request
from datetime import datetime, timezone

log = logging.getLogger("cadforge.webhooks")
_TIMEOUT = 5
_SKIP_KINDS = {"webhook"}


def _events_match(events: str, kind: str) -> bool:
    items = [e.strip().lower() for e in (events or "*").split(",") if e.strip()]
    if not items or "*" in items or "all" in items:
        return True
    return (kind or "").lower() in items


def _post(url: str, body: bytes, secret: str) -> int:
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "Owl-cad-Webhook/1.0",
        "X-OwlCAD-Event": "activity",
    }
    if secret:
        sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        headers["X-OwlCAD-Signature"] = "sha256=" + sig
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=_TIMEOUT) as resp:  # noqa: S310
        return int(resp.status or 0)


def deliver(url: str, payload: dict, secret: str = "") -> tuple[int, str]:
    """同步投递一次（供测试按钮使用），返回 (HTTP 状态码, 说明)。"""
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        status = _post(url, body, secret)
        return status, "HTTP %s" % status
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200]


def dispatch(db, user_id: int, kind: str, text: str, project_id: str = ""):
    """查找该用户启用的 Webhook 并在后台线程中投递（失败不影响主流程）。"""
    if (kind or "").lower() in _SKIP_KINDS:
        return
    try:
        from .models import Webhook

        rows = db.query(Webhook).filter(Webhook.user_id == user_id, Webhook.enabled.is_(True)).all()
        hooks = [(h.url, h.secret or "") for h in rows if _events_match(h.events or "*", kind or "")]
    except Exception:  # noqa: BLE001
        return
    if not hooks:
        return
    payload = {
        "event": "activity", "kind": kind or "", "text": text or "", "project_id": project_id or "",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    for url, secret in hooks:
        def _run(u=url, s=secret, p=payload):
            st, msg = deliver(u, p, s)
            if st == 0:
                log.warning("webhook 投递失败 %s: %s", u, msg)
        try:
            threading.Thread(target=_run, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass
