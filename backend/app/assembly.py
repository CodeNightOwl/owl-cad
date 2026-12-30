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
        return {"volume_mm3": 0.0, "area_mm2": 0.0, "centroid": [0, 0, 0], "bbox": None,
                "inertia": [[0.0] * 3 for _ in range(3)], "principal": [0.0, 0.0, 0.0]}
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
    # 惯性张量（有符号四面体积分，单位密度 mm⁵），再平移到质心
    v1, v2 = tris[:, 1], tris[:, 2]
    ss = v0 + v1 + v2
    cov = ((sign * np.einsum("ij,ij->i", v0, cr) / 120.0)[:, None, None] * (
        v0[:, :, None] * v0[:, None, :] + v1[:, :, None] * v1[:, None, :]
        + v2[:, :, None] * v2[:, None, :] + ss[:, :, None] * ss[:, None, :])).sum(axis=0)
    ii = np.eye(3)
    i_origin = np.trace(cov) * ii - cov
    c2 = float(np.dot(cen, cen))
    i_cen = i_origin - vol * (c2 * ii - np.outer(cen, cen))
    i_cen = 0.5 * (i_cen + i_cen.T)
    try:
        principal = np.sort(np.maximum(0.0, np.linalg.eigvalsh(i_cen)))
    except Exception:  # noqa: BLE001
        principal = np.diag(i_cen)
    return {"volume_mm3": round(vol, 3), "area_mm2": round(area, 3),
            "centroid": [round(float(x), 3) for x in cen],
            "bbox": {"min": [round(float(x), 3) for x in bmin], "max": [round(float(x), 3) for x in bmax]},
            "inertia": [[round(float(i_cen[i, j]), 2) for j in range(3)] for i in range(3)],
            "principal": [round(float(x), 2) for x in principal]}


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


def _norm3(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def _perp3(a: np.ndarray) -> np.ndarray:
    """返回与单位向量 a 垂直的任意单位向量。"""
    ref = np.array([1.0, 0.0, 0.0]) if abs(float(a[0])) < 0.9 else np.array([0.0, 1.0, 0.0])
    return _norm3(np.cross(a, ref))


# ── STEP 面级特征（用于同轴 / 相切 / 贴合等面配合）──────────────────────
_FEAT_CACHE: dict = {}
_FEAT_LIMIT = 60


def extract_step_features(step_path: str) -> list[dict]:
    """从 STEP 提取面级配合特征：完整圆柱面（孔/凸台）与平面面，坐标与 STL 模型坐标系一致。
    返回 [{"k":"cyl","p":[x,y,z],"a":[..],"r":r,"area":a}, {"k":"plane","p":[..],"n":[..],"area":a}]，
    按面积从大到小排序，最多返回 _FEAT_LIMIT 个。"""
    import os

    try:
        key = (str(step_path), float(os.path.getmtime(step_path)))
    except OSError:
        return []
    hit = _FEAT_CACHE.get(key)
    if hit is not None:
        return hit
    cyLs: list[dict] = []
    pls: list[dict] = []
    try:
        from build123d import import_step, GeomType
        from .cadlib import cylinder_params

        shp = import_step(str(step_path))
        for f in shp.faces():
            try:
                gt = f.geom_type
                area = float(f.area)
            except Exception:
                continue
            if area < 1e-6:
                continue
            if gt == GeomType.CYLINDER:
                try:
                    c, d, r = cylinder_params(f)
                    c = np.array([c.X, c.Y, c.Z], float)
                    d = _norm3([d.X, d.Y, d.Z])
                except Exception:
                    continue
                if r < 1e-6:
                    continue
                try:
                    vs = f.vertices()
                except Exception:
                    vs = []
                if not vs:
                    continue
                proj = [float(np.dot(np.array([v.X, v.Y, v.Z], float) - c, d)) for v in vs]
                h = max(proj) - min(proj)
                # 完整圆柱面积 = 2πrh；半圆柱/圆角面约为一半，剔除
                if h < 1e-6 or area < 0.9 * 2.0 * math.pi * r * h:
                    continue
                fc = f.center()
                cp = np.array([fc.X, fc.Y, fc.Z], float)
                p = c + d * float(np.dot(cp - c, d))
                # 凹面（孔）还是凸面（凸台）：面法向与径向一致为凸台
                boss = False
                try:
                    nv = f.normal_at()
                    nn = _norm3([nv.X, nv.Y, nv.Z])
                    out = cp - (c + d * float(np.dot(cp - c, d)))
                    boss = bool(np.dot(nn, out) > 0)
                except Exception:
                    pass
                cyLs.append({"k": "cyl", "p": [round(float(x), 4) for x in p], "a": [round(float(x), 5) for x in d],
                             "r": round(float(r), 4), "boss": boss, "area": round(area, 3)})
            elif gt == GeomType.PLANE:
                try:
                    fc = f.center()
                    nv = f.normal_at()
                    n = _norm3([nv.X, nv.Y, nv.Z])
                    p = [float(fc.X), float(fc.Y), float(fc.Z)]
                except Exception:
                    continue
                pls.append({"k": "plane", "p": [round(x, 4) for x in p], "n": [round(float(x), 5) for x in n],
                            "area": round(area, 3)})
    except Exception:
        cyLs, pls = [], []

    # 去重（同一几何面被拆分时合并）
    def _dedupe(lst, tol=1e-2):
        out = []
        for fd in sorted(lst, key=lambda x: -x.get("area", 0)):
            dup = False
            for g in out:
                if g["k"] != fd["k"]:
                    continue
                if np.linalg.norm(np.array(g["p"]) - np.array(fd["p"])) > tol:
                    continue
                if fd["k"] == "cyl":
                    if abs(g["r"] - fd["r"]) < tol and abs(float(np.dot(g["a"], fd["a"]))) > 0.999:
                        dup = True
                        break
                else:
                    if abs(float(np.dot(g["n"], fd["n"]))) > 0.999 and abs(float(np.dot(g["n"], np.array(fd["p"]) - np.array(g["p"])))) < tol:
                        dup = True
                        break
            if not dup:
                out.append(dict(fd))
        return out

    cyLs = _dedupe(cyLs)[: _FEAT_LIMIT // 2 + 10]
    pls = _dedupe(pls)
    feats = cyLs + pls[: max(4, _FEAT_LIMIT - len(cyLs))]
    for i, fd in enumerate(feats):
        fd["i"] = i
    _FEAT_CACHE[key] = feats
    if len(_FEAT_CACHE) > 256:
        _FEAT_CACHE.clear()
    return feats


# ── 旋转 / 姿态工具 ────────────────────────────────────────────────────
def _rot_from_to(v_from, v_to) -> np.ndarray:
    """最小旋转矩阵：把向量 v_from 转到 v_to 方向。"""
    a = _norm3(v_from)
    b = _norm3(v_to)
    if float(np.linalg.norm(a)) < 1e-12 or float(np.linalg.norm(b)) < 1e-12:
        return np.eye(3)
    c = float(np.clip(np.dot(a, b), -1.0, 1.0))
    if c > 1.0 - 1e-12:
        return np.eye(3)
    if c < -1.0 + 1e-9:
        u = _perp3(a)
        return 2.0 * np.outer(u, u) - np.eye(3)
    v = np.cross(a, b)
    K = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
    return np.eye(3) + K + (K @ K) / (1.0 + c)


def _euler_from_matrix(R: np.ndarray):
    """把旋转矩阵分解为 _rot_matrix(rx, ry, rz) 对应的欧拉角（度），R = Rz@Ry@Rx。"""
    sy = float(np.clip(-R[2, 0], -1.0, 1.0))
    ry = math.asin(sy)
    if abs(abs(sy) - 1.0) < 1e-6:
        rx = 0.0
        rz = math.atan2(-float(R[0, 1]), float(R[1, 1]))
    else:
        rx = math.atan2(float(R[2, 1]), float(R[2, 2]))
        rz = math.atan2(float(R[1, 0]), float(R[0, 0]))
    return math.degrees(rx), math.degrees(ry), math.degrees(rz)


def _item_pose(item: dict):
    c = np.array(item.get("center") or [0.0, 0.0, 0.0], float)
    R = _rot_matrix(float(item.get("rx", 0) or 0), float(item.get("ry", 0) or 0), float(item.get("rz", 0) or 0))
    t = np.array([float(item.get("x", 0) or 0), float(item.get("y", 0) or 0), float(item.get("z", 0) or 0)], float)
    return c, R, t


def _feat_world(item: dict, idx) -> dict:
    """把 item 的特征（模型局部坐标）按当前位姿变换到世界坐标。"""
    feats = item.get("feats") or []
    try:
        idx = int(idx)
    except (TypeError, ValueError):
        raise ValueError("面配合需要选择特征（圆柱面或平面）")
    if idx < 0 or idx >= len(feats):
        raise ValueError("配合所选特征不存在（模型可能已更新，请重新选择特征面）")
    f = feats[idx]
    c, R, t = _item_pose(item)
    p = R @ (np.asarray(f.get("p"), float) - c) + c + t
    if f.get("k") == "cyl":
        a = _norm3(R @ np.asarray(f.get("a"), float))
        return {"k": "cyl", "p": p, "a": a, "r": float(f.get("r", 0.0))}
    n = _norm3(R @ np.asarray(f.get("n"), float))
    return {"k": "plane", "p": p, "n": n}


def _set_rotation(b: dict, R_new: np.ndarray):
    rx, ry, rz = _euler_from_matrix(R_new)
    b["rx"] = round(rx, 6)
    b["ry"] = round(ry, 6)
    b["rz"] = round(rz, 6)


def _shift(b: dict, dt):
    b["x"] = round(float(b.get("x", 0) or 0) + float(dt[0]), 6)
    b["y"] = round(float(b.get("y", 0) or 0) + float(dt[1]), 6)
    b["z"] = round(float(b.get("z", 0) or 0) + float(dt[2]), 6)


def _rotate_item(b: dict, v_from, v_to) -> np.ndarray:
    """把 b 绕自身中心旋转，使世界方向 v_from 转到 v_to；返回旋转增量矩阵。"""
    Rd = _rot_from_to(v_from, v_to)
    _, R_old, _ = _item_pose(b)
    _set_rotation(b, Rd @ R_old)
    return Rd


def _apply_face_mate(a: dict, b: dict, m: dict):
    """面级配合：同轴/同心、相切、贴合。以 a 为基准移动/旋转 b。"""
    typ = str(m.get("type") or "").lower()
    af, bf = m.get("af"), m.get("bf")
    if af is None or bf is None or af == "" or bf == "":
        raise ValueError("面级配合需要为两个零件分别选择特征面")
    val = float(m.get("value", 0) or 0)
    fa = _feat_world(a, af)
    fb = _feat_world(b, bf)

    if typ in ("coaxial", "concentric", "同轴", "同心"):
        if fa["k"] != "cyl" or fb["k"] != "cyl":
            raise ValueError("同轴/同心配合需要两个圆柱面（孔或凸台）")
        target = fa["a"] if float(np.dot(fb["a"], fa["a"])) >= 0 else -fa["a"]
        _rotate_item(b, fb["a"], target)
        fb2 = _feat_world(b, m.get("bf"))
        des = fa["p"] + target * val
        _shift(b, des - fb2["p"])
        return

    if typ in ("flush", "coplanar", "coincident", "贴合", "共面"):
        if fa["k"] != "plane" or fb["k"] != "plane":
            raise ValueError("贴合配合需要两个平面")
        nA = fa["n"]
        _rotate_item(b, fb["n"], -nA)
        fb2 = _feat_world(b, m.get("bf"))
        s = float(np.dot(nA, fb2["p"] - fa["p"]))
        _shift(b, nA * (val - s))
        return

    if typ in ("tangent", "相切"):
        if fa["k"] == "cyl" and fb["k"] == "cyl":
            target = fa["a"] if float(np.dot(fb["a"], fa["a"])) >= 0 else -fa["a"]
            _rotate_item(b, fb["a"], target)
            fb2 = _feat_world(b, m.get("bf"))
            w = fb2["p"] - fa["p"]
            axial = float(np.dot(w, target))
            rad = w - target * axial
            if float(np.linalg.norm(rad)) < 1e-6:
                rad = _perp3(target)
            rad = _norm3(rad)
            internal = str(m.get("mode") or "").lower() in ("internal", "inner", "内切")
            dist = (abs(fa["r"] - fb2["r"]) if internal else fa["r"] + fb2["r"]) + val
            des = fa["p"] + target * axial + rad * dist
            _shift(b, des - fb2["p"])
            return
        if fa["k"] == "cyl" and fb["k"] == "plane":
            a_ax = fa["a"]
            target_n = a_ax if float(np.dot(fb["n"], a_ax)) >= 0 else -a_ax
            _rotate_item(b, fb["n"], target_n)
            fb2 = _feat_world(b, m.get("bf"))
            nB = fb2["n"]
            s = float(np.dot(nB, fa["p"] - fb2["p"]))
            sgn = 1.0 if s >= 0 else -1.0
            delta = s - sgn * (fa["r"] + val)
            _shift(b, nB * delta)
            return
        if fa["k"] == "plane" and fb["k"] == "cyl":
            nA = fa["n"]
            aB = fb["a"]
            t_ax = aB - nA * float(np.dot(aB, nA))
            if float(np.linalg.norm(t_ax)) < 1e-6:
                t_ax = _perp3(nA)
            t_ax = _norm3(t_ax)
            _rotate_item(b, aB, t_ax)
            fb2 = _feat_world(b, m.get("bf"))
            s = float(np.dot(nA, fb2["p"] - fa["p"]))
            sgn = 1.0 if s >= 0 else -1.0
            delta = sgn * (fb2["r"] + val) - s
            _shift(b, nA * delta)
            return
        # 平面-平面：相切 = 贴合
        nA = fa["n"]
        _rotate_item(b, fb["n"], -nA)
        fb2 = _feat_world(b, m.get("bf"))
        s = float(np.dot(nA, fb2["p"] - fa["p"]))
        _shift(b, nA * (val - s))
        return

    raise ValueError("不支持的配合类型：%s" % typ)


def apply_mates(items: list[dict], mates: list[dict]) -> list[dict]:
    """配合求解（顺序定位）：
    - align / distance：axis=x|y|z，b 与 a 在指定轴坐标对齐或按 value 偏移；
    - coaxial / concentric、tangent、flush：面级配合，用 af / bf 指定两侧特征下标（见 extract_step_features），
      value 为沿轴向 / 径向 / 法向的偏移。"""
    by_id = {it["id"]: dict(it) for it in items}
    for m in mates or []:
        a = by_id.get(m.get("a"))
        b = by_id.get(m.get("b"))
        if not a or not b:
            continue
        typ = str(m.get("type") or "").lower()
        if typ in ("coaxial", "concentric", "同轴", "同心", "tangent", "相切", "flush", "coplanar", "coincident", "贴合", "共面"):
            _apply_face_mate(a, b, m)
            continue
        axis = {"x": "x", "y": "y", "z": "z"}.get(str(m.get("axis", "z")).lower(), "z")
        if typ == "align":
            b[axis] = float(a.get(axis, 0) or 0)
        else:
            b[axis] = float(a.get(axis, 0) or 0) + float(m.get("value", 0) or 0)
    return [by_id[it["id"]] for it in items]
