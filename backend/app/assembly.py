# -*- coding: utf-8 -*-
"""装配几何：变换、干涉检查（体素采样 + 射线奇偶判定）、质量特性、爆炸与合并预览。"""
from __future__ import annotations

import math

import numpy as np

from . import mesh_adv


def _rot_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    rx, ry, rz = math.radians(rx), math.radians(ry), math.radians(rz)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def transform(tris: np.ndarray, item: dict) -> np.ndarray:
    out = tris.copy()
    center = out.reshape(-1, 3).mean(axis=0)
    R = _rot_matrix(float(item.get("rx", 0) or 0), float(item.get("ry", 0) or 0), float(item.get("rz", 0) or 0))
    flat = (out.reshape(-1, 3) - center) @ R.T
    flat += center
    flat += np.array([float(item.get("x", 0) or 0), float(item.get("y", 0) or 0), float(item.get("z", 0) or 0)])
    return flat.reshape(-1, 3, 3)


def mass_props(tris: np.ndarray) -> dict:
    if len(tris) == 0:
        return {"volume_mm3": 0.0, "area_mm2": 0.0, "centroid": [0, 0, 0], "bbox": None}
    v0 = tris[:, 0]
    cr = np.cross(tris[:, 1], tris[:, 2])
    vol6 = float(np.einsum("ij,ij->i", v0, cr).sum())
    vol = abs(vol6) / 6.0
    # 重心（有符号）
    sign = 1.0 if vol6 >= 0 else -1.0
    w = sign * np.einsum("ij,ij->i", v0, cr) / 24.0
    cen = (w[:, None] * (v0 + tris[:, 1] + tris[:, 2])).sum(axis=0) / max(vol, 1e-12)
    area = float(np.linalg.norm(np.cross(tris[:, 1] - v0, tris[:, 2] - v0), axis=1).sum() / 2.0)
    flat = tris.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    return {"volume_mm3": round(vol, 3), "area_mm2": round(area, 3),
            "centroid": [round(float(x), 3) for x in cen],
            "bbox": {"min": [round(float(x), 3) for x in bmin], "max": [round(float(x), 3) for x in bmax]}}


def _inside_mask(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """沿 +X 射线奇偶法判断点是否在封闭网格内。"""
    if len(points) == 0 or len(tris) == 0:
        return np.zeros(len(points), dtype=bool)
    # 射线方向 +X：使用 yz 平面内的 2D 重心判定，再比较 x
    # Möller-Trumbore 向量化：P(N,3) × T(M,3) → N*M 过大时抽样分块
    N = len(points)
    out = np.zeros(N, dtype=bool)
    block = max(1, int(2_000_000 // max(1, len(tris))))
    d = np.array([1.0, 0.0, 0.0])
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    pv = np.cross(d, e2)                      # (M,3)
    det = np.einsum("ij,ij->i", e1, pv)       # (M,)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    for s in range(0, N, block):
        pts = points[s:s + block]
        tv = pts[:, None, :] - v0[None, :, :]          # (n,M,3)
        u = np.einsum("nmi,mi->nm", tv, pv) * inv[None, :]
        qv = np.cross(tv, e1[None, :, :])              # (n,M,3)
        v = np.einsum("nmi,mi->nm", qv, np.broadcast_to(d, qv.shape[1:])) if False else np.einsum("nmi,mi->nm", qv, np.tile(d, (len(e1), 1))) * inv[None, :]
        t = np.einsum("mi,nmi->nm", e2, qv) * inv[None, :]
        hit = ok[None, :] & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-7)
        out[s:s + block] = (hit.sum(axis=1) % 2) == 1
    return out


def _sample_points(bmin, bmax, target: int = 1200) -> np.ndarray:
    size = np.maximum(bmax - bmin, 1e-6)
    vol = float(size[0] * size[1] * size[2])
    step = (vol / max(1, target)) ** (1 / 3.0)
    step = max(step, 0.5)
    nx = max(1, int(math.ceil(size[0] / step)))
    ny = max(1, int(math.ceil(size[1] / step)))
    nz = max(1, int(math.ceil(size[2] / step)))
    # 控制总点数
    while nx * ny * nz > 2600:
        step *= 1.25
        nx = max(1, int(math.ceil(size[0] / step)))
        ny = max(1, int(math.ceil(size[1] / step)))
        nz = max(1, int(math.ceil(size[2] / step)))
    xs = bmin[0] + (np.arange(nx) + 0.5) * size[0] / nx
    ys = bmin[1] + (np.arange(ny) + 0.5) * size[1] / ny
    zs = bmin[2] + (np.arange(nz) + 0.5) * size[2] / nz
    g = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), axis=-1).reshape(-1, 3)
    return g, float((size[0] / nx) * (size[1] / ny) * (size[2] / nz))


def interference(tris_a: np.ndarray, tris_b: np.ndarray) -> dict:
    if len(tris_a) == 0 or len(tris_b) == 0:
        return {"overlap": False, "volume_mm3": 0.0}
    fa, fb = tris_a.reshape(-1, 3), tris_b.reshape(-1, 3)
    amin, amax = fa.min(axis=0), fa.max(axis=0)
    bmin, bmax = fb.min(axis=0), fb.max(axis=0)
    imin = np.maximum(amin, bmin)
    imax = np.minimum(amax, bmax)
    if np.any(imax <= imin):
        return {"overlap": False, "volume_mm3": 0.0, "bbox": None}
    pts, vvol = _sample_points(imin, imax)
    in_a = _inside_mask(pts, tris_a)
    if not in_a.any():
        return {"overlap": False, "volume_mm3": 0.0, "bbox": None}
    in_b = _inside_mask(pts[in_a], tris_b)
    n = int(in_b.sum())
    est = n * vvol
    # 仅表面接触/极小重叠视为无干涉
    overlap = est > max(1.0, 1e-4 * min(float(np.linalg.norm(np.cross(tris_a[:, 1] - tris_a[:, 0], tris_a[:, 2] - tris_a[:, 0]), axis=1).sum()),
                                           float(np.linalg.norm(np.cross(tris_b[:, 1] - tris_b[:, 0], tris_b[:, 2] - tris_b[:, 0]), axis=1).sum())))
    return {"overlap": bool(overlap), "volume_mm3": round(est, 2),
            "bbox": {"min": [round(float(x), 2) for x in imin], "max": [round(float(x), 2) for x in imax]},
            "sample_voxel": round(vvol, 3)}


def apply_mates(items: list[dict], mates: list[dict]) -> list[dict]:
    """配合求解（简单顺序定位）：type=distance/align，axis=x|y|z，b 相对 a 的间隙或对齐。"""
    by_id = {it["id"]: dict(it) for it in items}
    for m in mates or []:
        a = by_id.get(m.get("a"))
        b = by_id.get(m.get("b"))
        if not a or not b:
            continue
        axis = {"x": "x", "y": "y", "z": "z"}.get(str(m.get("axis", "z")).lower(), "z")
        if m.get("type") == "align":
            b[axis] = float(a.get(axis, 0) or 0)
        else:
            b[axis] = float(a.get(axis, 0) or 0) + float(m.get("value", 0) or 0)
    return [by_id[it["id"]] for it in items]
