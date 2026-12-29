# -*- coding: utf-8 -*-
"""实时协同：WebSocket 房间（成员在线状态 / 页签 / 光标 / 聊天 / 元素锁定 / 同步消息）+ 成员轮询兜底。

连接：ws(s)://<host>/api/projects/{pid}/collab?token=<JWT>[&tab=<页签>]
消息（JSON）：
  C→S  {"type":"tab","tab":"sketch"} / {"type":"cursor","cursor":{...}} / {"type":"chat","text":"..."}
       {"type":"lock","target":"feature:3"} / {"type":"unlock"} / {"type":"sync","data":{...}} / {"type":"ping"}
  S→C  {"type":"init","you":id,"members":[...],"history":[聊天记录]} / {"type":"presence","members":[...]}
       {"type":"tab"|"cursor"|"lock"|"unlock"|"sync","from":id,"name":"...",...} / {"type":"chat","from":id,"name":"...","text":"..."}
       {"type":"pong","t":...}
"""
from __future__ import annotations

import json
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from . import security
from .database import SessionLocal, get_db
from .models import Project, User, new_id
from .security import get_current_user
from .service import get_owned

router = APIRouter(prefix="/api")

_COLORS = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"]
_ROOM_TTL = 45.0       # 超过该秒数未出现（ping）的成员在轮询兜底中视为离线
_MAX_MEMBERS = 16
_CHAT_HISTORY = 40

_LOCK = threading.Lock()
_ROOMS: dict[str, dict] = {}   # pid -> {"members": {mid: rec}, "history": [chat...], "seq": int}


def _room(pid: str) -> dict:
    r = _ROOMS.get(pid)
    if r is None:
        if len(_ROOMS) >= 64:
            now = time.time()
            for k in [k for k, v in list(_ROOMS.items()) if not v.get("members") and now - float(v.get("touched") or 0) > 600]:
                _ROOMS.pop(k, None)
            while len(_ROOMS) >= 64:
                _ROOMS.pop(next(iter(_ROOMS)), None)
        r = {"members": {}, "history": [], "seq": 0, "touched": time.time()}
        _ROOMS[pid] = r
    r["touched"] = time.time()
    return r


def _public(m: dict) -> dict:
    return {k: m.get(k) for k in ("id", "user", "name", "color", "tab", "cursor", "lock", "joined")}


def _members(pid: str, prune: bool = False) -> list[dict]:
    with _LOCK:
        r = _ROOMS.get(pid)
        if not r:
            return []
        if prune:
            now = time.time()
            for k in [k for k, m in r["members"].items() if now - float(m.get("last_seen") or 0) > _ROOM_TTL]:
                r["members"].pop(k, None)
        return [_public(m) for m in r["members"].values()]


async def _broadcast(pid: str, msg: dict, exclude: str | None = None) -> None:
    with _LOCK:
        r = _ROOMS.get(pid)
        socks = [(mid, m.get("_ws")) for mid, m in (r["members"].items() if r else [])]
    text = json.dumps(msg, ensure_ascii=False)
    for mid, ws in socks:
        if mid == exclude or ws is None:
            continue
        try:
            await ws.send_text(text)
        except Exception:  # noqa: BLE001
            pass


@router.get("/projects/{pid}/collab/members")
def collab_members(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """轮询兜底：返回当前在线成员（WebSocket 不可用或仅需只读在线列表时使用）。"""
    get_owned(db, user, pid)
    return {"ok": True, "members": _members(pid, prune=True), "ttl": _ROOM_TTL}


@router.websocket("/projects/{pid}/collab")
async def collab_ws(ws: WebSocket, pid: str, token: str = Query(""), tab: str = Query("")):
    # 鉴权：JWT 查询参数（浏览器 WebSocket 不能自定义请求头）
    payload = security.decode_token(token or "")
    db = SessionLocal()
    try:
        uid = None
        if payload and str(payload.get("sub") or "").isdigit():
            uid = int(payload["sub"])
        u = db.get(User, uid) if uid is not None else None
        p = db.query(Project).filter(Project.id == pid, Project.user_id == u.id).first() if u else None
        if u is None or p is None:
            await ws.close(code=4403)
            return
        name = u.username
        pname = p.name
        with _LOCK:
            r = _room(pid)
            if len(r["members"]) >= _MAX_MEMBERS:
                await ws.close(code=4429)
                return
        await ws.accept()
    finally:
        db.close()

    mid = new_id()[:10]
    with _LOCK:
        r = _room(pid)
        color = _COLORS[r["seq"] % len(_COLORS)]
        r["seq"] += 1
        rec = {"id": mid, "user": u.id, "name": name, "color": color, "tab": (tab or "")[:40], "cursor": None,
               "lock": None, "joined": time.time(), "last_seen": time.time(), "_ws": ws}
        r["members"][mid] = rec
        members = list(r["members"].values())
        history = list(r["history"])
        # 新成员继承房间当前锁
        lock = next((m["lock"] for m in members if m.get("lock")), None)
    await ws.send_text(json.dumps({"type": "init", "you": mid, "name": name, "color": color, "project": pname,
                                   "members": [_public(m) for m in members], "history": history, "lock": lock},
                                  ensure_ascii=False))
    await _broadcast(pid, {"type": "presence", "members": _members(pid), "joined": {"id": mid, "name": name, "color": color}}, exclude=mid)

    try:
        while True:
            raw = await ws.receive_text()
            if len(raw) > 64 * 1024:
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            typ = str(msg.get("type") or "")
            with _LOCK:
                rec = _ROOMS.get(pid, {}).get("members", {}).get(mid)
                if rec is None:
                    break
                rec["last_seen"] = time.time()
            if typ == "ping":
                await ws.send_text(json.dumps({"type": "pong", "t": time.time()}))
            elif typ == "tab":
                tabv = str(msg.get("tab") or "")[:40]
                with _LOCK:
                    rec["tab"] = tabv
                await _broadcast(pid, {"type": "tab", "from": mid, "name": name, "color": color, "tab": tabv}, exclude=mid)
            elif typ == "cursor":
                cur = msg.get("cursor")
                cur = cur if isinstance(cur, (dict, list)) else None
                with _LOCK:
                    rec["cursor"] = cur
                await _broadcast(pid, {"type": "cursor", "from": mid, "name": name, "color": color, "cursor": cur}, exclude=mid)
            elif typ == "chat":
                text = str(msg.get("text") or "").strip()[:500]
                if not text:
                    continue
                item = {"type": "chat", "from": mid, "name": name, "color": color, "text": text, "t": time.time()}
                with _LOCK:
                    hist = _room(pid)["history"]
                    hist.append(item)
                    del hist[:-_CHAT_HISTORY]
                await _broadcast(pid, item)
            elif typ == "lock":
                target = str(msg.get("target") or "")[:120]
                if not target:
                    continue
                with _LOCK:
                    holder = next((m for m in _room(pid)["members"].values() if m.get("lock") == target), None)
                    if holder is not None and holder["id"] != mid:
                        ok, holder_name = False, holder["name"]
                    else:
                        rec["lock"] = target
                        ok, holder_name = True, name
                if ok:
                    await _broadcast(pid, {"type": "lock", "from": mid, "name": name, "color": color, "target": target})
                else:
                    await ws.send_text(json.dumps({"type": "lock_denied", "target": target, "holder": holder_name}, ensure_ascii=False))
            elif typ == "unlock":
                with _LOCK:
                    rec["lock"] = None
                await _broadcast(pid, {"type": "unlock", "from": mid, "name": name})
            elif typ == "sync":
                data = msg.get("data")
                await _broadcast(pid, {"type": "sync", "from": mid, "name": name, "color": color, "data": data}, exclude=mid)
            elif typ == "leave":
                break
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        with _LOCK:
            r = _ROOMS.get(pid)
            if r:
                m = r["members"].pop(mid, None)
                if m is not None and m.get("lock"):
                    # 离开时自动释放持有的锁，并保留最近聊天记录（空房间按 TTL 回收）
                    m["lock"] = None
                r["touched"] = time.time()
        try:
            await _broadcast(pid, {"type": "presence", "members": _members(pid), "left": {"id": mid, "name": name}})
        except Exception:  # noqa: BLE001
            pass
