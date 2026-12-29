# -*- coding: utf-8 -*-
"""装配运动仿真：旋转 / 平移 / 爆炸驱动，逐帧渲染 GIF 并检测干涉时间线。

驱动列表 drivers：[{item: 零件id, type: "rotate"|"translate"|"explode", axis: "x"|"y"|"z",
from: 起始值, to: 结束值, start: 0~1 起始时刻, end: 0~1 结束时刻}]
- rotate：绕零件自身质心旋转，from/to 为角度（°），axis 为旋转轴；
- translate：沿 axis 平移，from/to 为相对初始位置的位移（mm）；
- explode：沿「装配中心 → 零件质心」方向爆炸，from/to 为爆炸系数（与装配爆炸一致）。
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import assembly, mesh_formats


def _clamp01(v: float) -> float:
    return 0.0 if v < 0 else (1.0 if v > 1 else float(v))


def _ease(t: float) -> float:
    t = _clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def _norm_driver(d: dict) -> dict | None:
    if not isinstance(d, dict) or not d.get("item"):
        return None
    typ = str(d.get("type") or "translate").lower()
    if typ not in ("rotate", "translate", "explode"):
        typ = "translate"
    axis = str(d.get("axis") or ("z" if typ == "rotate" else "y")).lower()
    if axis not in ("x", "y", "z"):
        axis = "z"
    try:
        frm = float(d.get("from", 0.0) or 0.0)
        to = float(d.get("to", 0.0) or 0.0)
        st = _clamp01(float(d.get("start", 0.0) if d.get("start") is not None else 0.0))
        en = _clamp01(float(d.get("end", 1.0) if d.get("end") is not None else 1.0))
    except (TypeError, ValueError):
        return None
    if en <= st:
        en = min(1.0, st + 0.01)
    return {"item": str(d.get("item")), "type": typ, "axis": axis, "from": frm, "to": to, "start": st, "end": en}


def _drivers_by_item(drivers: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for d in drivers:
        nd = _norm_driver(d)
        if nd is not None:
            out.setdefault(nd["item"], []).append(nd)
    return out


def _pose(base: dict, ds: list[dict], t: float, center: np.ndarray | None, centroid: np.ndarray | None) -> dict:
    it = dict(base)
    ax = {"x": 0, "y": 1, "z": 2}
    for d in ds:
        u = _ease((t - d["start"]) / max(1e-9, d["end"] - d["start"]))
        val = d["from"] + (d["to"] - d["from"]) * u
        if d["type"] == "rotate":
            key = "r" + d["axis"]
            it[key] = float(it.get(key, 0) or 0) + val
        elif d["type"] == "translate":
            it[d["axis"]] = float(it.get(d["axis"], 0) or 0) + val
        elif d["type"] == "explode":
            if center is None or centroid is None:
                continue
            dv = np.asarray(centroid, dtype=np.float64) - center
            dist = float(np.linalg.norm(dv))
            if dist < 1e-6:
                continue
            unit = dv / dist
            off = unit * val * (dist + 30.0)
            for k, c in enumerate("xyz"):
                it[c] = float(it.get(c, 0) or 0) + float(off[k])
    return it


def _frame_tris(raw: list[np.ndarray], items: list[dict], by_item: dict, t: float, center, centroids) -> list[np.ndarray]:
    out = []
    for i, (tr, base) in enumerate(zip(raw, items)):
        ds = by_item.get(base["id"]) or []
        pose = _pose(base, ds, t, center, centroids[i]) if ds else base
        out.append(assembly.transform(tr, pose))
    return out


def _composite(raw_tris: list[np.ndarray], colors: list[str], bg=(246, 248, 251), yaw=35.0, pitch=25.0,
               size=420, center=None, scale=None):
    """按深度从远到近合成各零件（各自颜色）到一张画布。"""
    from PIL import Image, ImageChops

    canvas = Image.new("RGB", (size, size), bg)
    bg_img = Image.new("RGB", (size, size), bg)
    ya, pa = math.radians(yaw), math.radians(pitch)
    cz, sz = math.cos(ya), math.sin(ya)
    cx, sx = math.cos(pa), math.sin(pa)
    R = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    c = np.asarray(center, dtype=np.float64)
    order = []
    for i, tr in enumerate(raw_tris):
        if tr is None or len(tr) == 0:
            continue
        d = float(((tr.reshape(-1, 3) - c) @ R.T)[:, 2].mean())
        order.append((d, i))
    order.sort(key=lambda x: x[0])
    for _d, i in order:
        col = colors[i] if i < len(colors) and colors[i] else mesh_formats.DEFAULT_COLOR
        img = mesh_formats.render_frame(raw_tris[i], yaw=yaw, pitch=pitch, size=size, color=col, bg=bg,
                                        zoom=0.86, center=center, scale=scale)
        mask = ImageChops.difference(img, bg_img).convert("L").point(lambda v: 255 if v > 6 else 0)
        canvas.paste(img, (0, 0), mask)
    return canvas


def simulate(raw: list[np.ndarray], items: list[dict], drivers: list[dict], frames: int = 24,
             check_every: int = 2, size: int = 420, duration: int = 80, yaw: float = 35.0, pitch: float = 25.0,
             colors: list[str] | None = None, out_path: str | None = None) -> dict:
    """运行运动仿真。raw 为各零件原始（未变换）三角网格，items 为装配项（含基础位姿 x/y/z/rx/ry/rz）。"""
    if not raw or not items or len(raw) != len(items):
        raise ValueError("装配中没有可仿真的零件")
    frames = max(4, min(72, int(frames)))
    check_every = max(1, min(frames, int(check_every)))
    size = max(200, min(720, int(size)))
    by_item = _drivers_by_item(drivers or [])
    ids = {it["id"] for it in items}
    unknown = [k for k in by_item if k not in ids]
    # 基准位姿下的质心（用于爆炸方向）
    base_tris = [assembly.transform(tr, it) for tr, it in zip(raw, items)]
    cents = [assembly.mass_props(t)["centroid"] for t in base_tris]
    center = np.mean(np.asarray(cents, dtype=np.float64), axis=0) if cents else np.zeros(3)
    if colors is None:
        pal = ["#5b8def", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"]
        colors = [items[i].get("color") or pal[i % len(pal)] for i in range(len(items))]

    # 逐帧几何
    all_frames: list[list[np.ndarray]] = []
    for k in range(frames):
        t = k / float(frames - 1)
        all_frames.append(_frame_tris(raw, items, by_item, t, center, cents))
    # 统一视野（覆盖全部帧）
    stack = np.concatenate([np.concatenate(f, axis=0) for f in all_frames], axis=0)
    flat = stack.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    ctr = (bmin + bmax) / 2.0
    rad = float(np.linalg.norm(flat - ctr, axis=1).max()) if len(flat) else 1.0
    scale = size * 0.5 * 0.86 / max(rad, 1e-6)

    # 干涉时间线
    pairs = [(i, j) for i in range(len(items)) for j in range(i + 1, len(items))
             if items[i].get("visible", True) and items[j].get("visible", True)]
    timeline = []
    coll: dict[tuple[int, int], dict] = {}
    for k in range(frames):
        if k % check_every != 0 and k != frames - 1:
            continue
        hrs = []
        fr = all_frames[k]
        for i, j in pairs:
            try:
                r = assembly.interference(fr[i], fr[j])
            except Exception:  # noqa: BLE001
                continue
            if r.get("overlap"):
                rec = {"a": items[i]["id"], "b": items[j]["id"], "a_name": items[i].get("name") or items[i]["id"],
                       "b_name": items[j].get("name") or items[j]["id"], "volume_mm3": r.get("volume_mm3", 0.0)}
                hrs.append(rec)
                c = coll.setdefault((i, j), {"a": rec["a"], "b": rec["b"], "a_name": rec["a_name"], "b_name": rec["b_name"],
                                             "frames": [], "max_volume_mm3": 0.0})
                c["frames"].append(k)
                c["max_volume_mm3"] = max(c["max_volume_mm3"], float(r.get("volume_mm3") or 0.0))
        timeline.append({"frame": k, "t": round(k / float(frames - 1), 3), "interferences": hrs})

    # 渲染
    imgs = []
    for k in range(frames):
        imgs.append(_composite(all_frames[k], colors, yaw=yaw, pitch=pitch, size=size, center=ctr, scale=scale))
    collisions = []
    for (i, j), c in sorted(coll.items(), key=lambda kv: kv[1]["frames"][0]):
        collisions.append({"a": c["a"], "b": c["b"], "a_name": c["a_name"], "b_name": c["b_name"],
                           "frames": c["frames"], "first_frame": c["frames"][0], "last_frame": c["frames"][-1],
                           "max_volume_mm3": round(c["max_volume_mm3"], 2)})
    info = {
        "ok": True, "frames": frames, "duration_ms": int(duration), "size": size, "fps": round(1000.0 / max(1, duration), 1),
        "drivers": [d for ds in by_item.values() for d in ds], "unknown_items": unknown,
        "items": [{"id": it["id"], "name": it.get("name") or it["id"], "color": colors[i]} for i, it in enumerate(items)],
        "timeline": timeline, "collisions": collisions, "has_collision": bool(collisions),
        "bbox": {"min": [round(float(x), 2) for x in bmin], "max": [round(float(x), 2) for x in bmax]},
    }
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        if not mesh_formats.frames_to_gif(imgs, str(out_path), duration=int(duration)):
            raise ValueError("GIF 编码失败")
        info["gif_kb"] = round(Path(out_path).stat().st_size / 1024.0, 1)
    else:
        info["_frames"] = imgs
    return info


def default_drivers(items: list[dict], kind: str = "rotate") -> list[dict]:
    """为装配生成默认演示驱动：旋转（第 2 个零件绕 Z 转 90°）或爆炸。"""
    if not items:
        return []
    if kind == "explode":
        return [{"item": it["id"], "type": "explode", "from": 0.0, "to": 1.0, "start": 0.0, "end": 1.0} for it in items]
    return [{"item": items[0]["id"], "type": "rotate", "axis": "z", "from": 0.0, "to": 90.0, "start": 0.0, "end": 1.0}]
