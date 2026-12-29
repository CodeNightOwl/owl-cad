# -*- coding: utf-8 -*-
"""网格/打印前处理：STL 拓扑分析、修复、简化、自动摆向、壁厚估算与支撑提示（纯 numpy）。"""
from __future__ import annotations

import io
import math
import struct

import numpy as np

_DTYPE = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])


def read_stl_bytes(data: bytes) -> np.ndarray:
    """读取 STL（二进制/ASCII），返回 (N,3,3) float64。"""
    tris = None
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + n * 50 == len(data):
            arr = np.frombuffer(data, dtype=_DTYPE, count=n, offset=84)
            tris = arr["v"].astype(np.float64).copy()
    if tris is None:
        txt = data.decode("utf-8", "ignore")
        verts = []
        for ln in txt.splitlines():
            s = ln.strip()
            if s.startswith("vertex"):
                parts = s.split()
                if len(parts) >= 4:
                    verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        if not verts or len(verts) % 3:
            raise ValueError("无法解析 STL 文件")
        tris = np.array(verts, dtype=np.float64).reshape(-1, 3, 3)
    return tris


def write_stl_bytes(tris: np.ndarray, header: bytes = b"Owl-cad mesh") -> bytes:
    tris = np.asarray(tris, dtype=np.float64)
    n = len(tris)
    out = bytearray()
    out += header[:80].ljust(80, b" ")
    out += struct.pack("<I", n)
    v = tris.astype("<f4")
    nrm = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    for i in range(n):
        out += nrm[i].tobytes()
        out += v[i].tobytes()
        out += b"\x00\x00"
    return bytes(out)


def _weld_index(tris: np.ndarray, eps: float = 1e-5) -> tuple[np.ndarray, np.ndarray]:
    """按量化坐标焊接顶点，返回 (unique_verts[M,3], faces[F,3])。"""
    flat = tris.reshape(-1, 3)
    key = np.round(flat / max(eps, 1e-9)).astype(np.int64)
    _, idx, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    verts = flat[idx]
    faces = inv.reshape(-1, 3)
    return verts, faces


def _edge_stats(faces: np.ndarray):
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]], axis=0)
    # 无向边
    a = np.minimum(e[:, 0], e[:, 1])
    b = np.maximum(e[:, 0], e[:, 1])
    und = np.stack([a, b], axis=1)
    uniq, counts = np.unique(und, axis=0, return_counts=True)
    boundary = uniq[counts == 1]
    nonmanifold = uniq[counts > 2]
    return uniq, counts, boundary, nonmanifold, e


def _components(nv: int, faces: np.ndarray) -> int:
    parent = np.arange(nv)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in faces:
        r0 = find(int(f[0]))
        for k in (1, 2):
            rk = find(int(f[k]))
            if rk != r0:
                parent[rk] = r0
    roots = {find(int(f[0])) for f in faces}
    return len(roots)


def _fill_holes(verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """用扇形三角填充边界环（简单孔洞），返回新顶点与面。"""
    _, _, boundary, _, _ = _edge_stats(faces)
    if len(boundary) == 0:
        return verts, faces, 0
    # 有向边不在边界上的判断
    dir_edges = {}
    for f in faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            dir_edges[(int(a), int(b))] = True
    bset = {(int(a), int(b)) for a, b in boundary}
    bset |= {(b, a) for a, b in list(bset)}
    # 收集定向边界边：面中方向存在而反向不存在
    bedges = {}
    for f in faces:
        for a, b in ((int(f[0]), int(f[1])), (int(f[1]), int(f[2])), (int(f[2]), int(f[0]))):
            if (b, a) not in dir_edges:
                bedges.setdefault(a, []).append(b)
    used = set()
    new_v = [verts]
    new_f = [faces]
    nv = len(verts)
    filled = 0
    for start in list(bedges.keys()):
        if start in used:
            continue
        loop = [start]
        cur = start
        ok = True
        while True:
            nxts = [b for b in bedges.get(cur, []) if (cur, b) not in used]
            if not nxts:
                ok = False
                break
            nxt = nxts[0]
            used.add((cur, nxt))
            if nxt == start:
                break
            loop.append(nxt)
            cur = nxt
            if len(loop) > 20000:
                ok = False
                break
        if not ok or len(loop) < 3:
            continue
        pts = verts[loop]
        c = pts.mean(axis=0)
        ci = nv + len(new_v) - 1
        new_v.append(c.reshape(1, 3))
        # 边界环方向与孔洞相反，填充三角需反向
        tri = np.array([[ci, loop[(i + 1) % len(loop)], loop[i]] for i in range(len(loop))], dtype=np.int64)
        new_f.append(tri)
        nv += 1
        filled += len(tri)
    return np.concatenate(new_v, axis=0), np.concatenate(new_f, axis=0), filled


def analyze(tris: np.ndarray) -> dict:
    if len(tris) == 0:
        return {"ok": False, "error": "空网格"}
    verts, faces = _weld_index(tris)
    # 去掉退化面
    good = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    deg_faces = int((~good).sum())
    faces_g = faces[good]
    fa = tris[:, 0]
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    areas = np.linalg.norm(cr, axis=1) / 2.0
    degen_area = int((areas < 1e-9).sum())
    # 重复面
    sf = np.sort(faces_g, axis=1)
    _, cnt_dup = np.unique(sf, axis=0, return_counts=True)
    dup = int((cnt_dup - 1).sum())
    uniq, counts, boundary, nonman, e = _edge_stats(faces_g) if len(faces_g) else (np.zeros((0, 2), int), np.zeros(0), np.zeros((0, 2), int), np.zeros((0, 2), int), np.zeros((0, 2), int))
    comps = _components(len(verts), faces_g) if len(faces_g) else 0
    vol = float(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6.0)
    bmin = tris.reshape(-1, 3).min(axis=0)
    bmax = tris.reshape(-1, 3).max(axis=0)
    size = bmax - bmin
    # 体积为负说明法线整体朝内
    inverted = vol < 0
    issues = []
    if boundary.size:
        issues.append("存在 %d 条开放边（非水密）" % len(boundary))
    if nonman.size:
        issues.append("存在 %d 条非流形边" % len(nonman))
    if degen_area or deg_faces:
        issues.append("存在退化三角面 %d 个" % max(degen_area, deg_faces))
    if dup:
        issues.append("存在重复面 %d 个" % dup)
    if comps > 1:
        issues.append("网格包含 %d 个独立壳体" % comps)
    if inverted:
        issues.append("法线方向整体朝内")
    return {
        "ok": True,
        "triangles": int(len(tris)),
        "vertices": int(len(verts)),
        "edges": int(len(uniq)),
        "boundary_edges": int(len(boundary)),
        "nonmanifold_edges": int(len(nonman)),
        "degenerate": int(max(degen_area, deg_faces)),
        "duplicate_faces": dup,
        "shells": int(comps),
        "watertight": bool(len(boundary) == 0 and len(nonman) == 0),
        "volume_mm3": round(abs(vol), 3),
        "area_mm2": round(float(areas.sum()), 3),
        "inverted": bool(inverted),
        "bbox": {"min": [round(float(x), 3) for x in bmin], "max": [round(float(x), 3) for x in bmax],
                 "size": [round(float(x), 3) for x in size]},
        "issues": issues,
    }


def repair(tris: np.ndarray) -> tuple[np.ndarray, dict]:
    """焊接顶点、去退化面、去重复面、统一朝外、填充简单孔洞。"""
    verts, faces = _weld_index(tris)
    good = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    removed_degen = int((~good).sum())
    faces = faces[good]
    # 按顶点坐标重算法线
    sf = np.sort(faces, axis=1)
    _, first = np.unique(sf, axis=0, return_index=True)
    removed_dup = int(len(faces) - len(first))
    faces = faces[np.sort(first)]
    # 去掉零面积
    p = verts[faces]
    ar = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    keep = ar > 1e-8
    removed_degen += int((~keep).sum())
    faces = faces[keep]
    # 填洞
    verts, faces, filled = _fill_holes(verts, faces)
    p = verts[faces]
    vol = float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6.0)
    flipped = False
    if vol < 0:
        faces = faces[:, [0, 2, 1]]
        flipped = True
    out = verts[faces]
    info = {"removed_degenerate": removed_degen, "removed_duplicate": removed_dup, "filled_triangles": int(filled),
            "flipped_normals": flipped}
    return out, info


def simplify(tris: np.ndarray, ratio: float = 0.5) -> tuple[np.ndarray, dict]:
    """QEM 边折叠简化：ratio 0.02~0.95，网格越稀疏越小；保持流形与水密，避免翻转。"""
    import heapq

    ratio = max(0.02, min(0.98, float(ratio)))
    verts, faces = _weld_index(tris)
    verts = verts.astype(np.float64)
    faces = faces.astype(np.int64)
    before = int(len(faces))
    target = max(12, int(round(before * (1.0 - ratio))))
    if before <= target:
        return verts[faces], {"before": before, "after": before, "ratio": 0.0}
    nv = len(verts)
    # 四元误差矩阵（4x4 对称），按面积加权
    Q = np.zeros((nv, 4, 4))
    vf: list[set[int]] = [set() for _ in range(nv)]
    for fi in range(len(faces)):
        a, b, c = int(faces[fi, 0]), int(faces[fi, 1]), int(faces[fi, 2])
        vf[a].add(fi)
        vf[b].add(fi)
        vf[c].add(fi)
        p0, p1, p2 = verts[a], verts[b], verts[c]
        n = np.cross(p1 - p0, p2 - p0)
        area2 = float(np.linalg.norm(n))
        if area2 < 1e-12:
            continue
        n = n / area2
        d = -float(n @ p0)
        pl = np.append(n, d)
        Q[a] += (area2 / 2.0) * np.outer(pl, pl)
        Q[b] += (area2 / 2.0) * np.outer(pl, pl)
        Q[c] += (area2 / 2.0) * np.outer(pl, pl)
    alive_v = [True] * nv
    alive_f = [True] * len(faces)
    fverts = {fi: [int(faces[fi, 0]), int(faces[fi, 1]), int(faces[fi, 2])] for fi in range(len(faces))}
    version = [0] * nv
    live_faces = before

    def vneighbors(v: int) -> set[int]:
        out = set()
        for fi in vf[v]:
            if alive_f[fi]:
                for x in fverts[fi]:
                    if x != v:
                        out.add(x)
        return out

    def edge_pos(a: int, b: int):
        q = Q[a] + Q[b]
        A = q[:3, :3]
        rhs = -q[:3, 3]
        cands = []
        try:
            if abs(np.linalg.det(A)) > 1e-9:
                p = np.linalg.solve(A, rhs)
                if np.all(np.isfinite(p)) and np.linalg.norm(p - (verts[a] + verts[b]) / 2) < 4 * (np.linalg.norm(verts[a] - verts[b]) + 1e-9):
                    cands.append(p)
        except Exception:
            pass
        cands.extend([(verts[a] + verts[b]) / 2.0, verts[a], verts[b]])
        best_p = cands[-1]
        best_c = None
        for p in cands:
            ph = np.append(p, 1.0)
            c = float(ph @ q @ ph)
            if best_c is None or c < best_c:
                best_c = c
                best_p = p
        return np.asarray(best_p, dtype=np.float64), max(0.0, float(best_c))

    def push(a: int, b: int, heap, counter):
        if a > b:
            a, b = b, a
        pos, cost = edge_pos(a, b)
        counter[0] += 1
        heapq.heappush(heap, (cost, counter[0], a, b, version[a], version[b], pos))

    heap: list = []
    counter = [0]
    seen = set()
    for fi in range(len(faces)):
        a, b, c = fverts[fi]
        for u, w in ((a, b), (b, c), (c, a)):
            k = (min(u, w), max(u, w))
            if k not in seen:
                seen.add(k)
                push(k[0], k[1], heap, counter)

    def try_collapse(a: int, b: int, pos: float):
        # 共享面
        shared = [fi for fi in (vf[a] & vf[b]) if alive_f[fi]]
        if len(shared) < 1 or len(shared) > 2:
            return None
        if any(alive_v[x] is False for x in (a, b)):
            return None
        na = vneighbors(a) - {b}
        nb = vneighbors(b) - {a}
        common = (na & nb)
        opp = set()
        for fi in shared:
            for x in fverts[fi]:
                if x != a and x != b:
                    opp.add(x)
        if common != opp:
            return None  # 破坏流形（link condition）
        if len(shared) == 2 and len(opp) != 2:
            return None
        npos = np.array(pos, dtype=np.float64)
        # 检查受影响面不翻转、不退化
        affected = (vf[a] | vf[b])
        for fi in affected:
            if not alive_f[fi] or fi in shared:
                continue
            fv = fverts[fi]
            old = verts[fv[0]], verts[fv[1]], verts[fv[2]]
            on = np.cross(old[1] - old[0], old[2] - old[0])
            oa = float(np.linalg.norm(on))
            if oa < 1e-12:
                continue
            nfv = [npos if x == a or x == b else verts[x] for x in fv]
            nn = np.cross(nfv[1] - nfv[0], nfv[2] - nfv[0])
            na2 = float(np.linalg.norm(nn))
            if na2 < 1e-10:
                return None
            # 共线/重合面检查：新面出现重复顶点
            if len({tuple(np.round(p, 6)) for p in nfv}) < 3:
                return None
            if float(nn @ on) / (na2 * oa) < 0.2:
                return None
        # 合并 a 到 b
        for fi in shared:
            alive_f[fi] = False
        for fi in list(vf[a]):
            if fi in shared:
                continue
            if not alive_f[fi]:
                continue
            fv = fverts[fi]
            for k in range(3):
                if fv[k] == a:
                    fv[k] = b
            vf[b].add(fi)
        vf[a] = set()
        alive_v[a] = False
        verts[b] = npos
        Q[b] = Q[a] + Q[b]
        version[b] += 1
        version[a] += 1
        alive_v[a] = False
        return len(shared)

    while heap and live_faces > target:
        cost, _cnt, a, b, va, vb, pos = heapq.heappop(heap)
        if not (alive_v[a] and alive_v[b]) or version[a] != va or version[b] != vb:
            continue
        # 尝试候选位置：优先 QEM 位置，失败则中点/端点
        done = False
        for cand in (pos, (verts[a] + verts[b]) / 2.0, verts[a], verts[b]):
            nrem = try_collapse(a, b, cand)
            if nrem is not None:
                live_faces -= nrem
                done = True
                break
        if not done:
            continue
        # 更新受影响邻边
        neigh = vneighbors(b)
        for x in neigh:
            if alive_v[x] and (b, x) not in seen:
                pass
            push(b, x, heap, counter)
        # 注意：try_collapse 中 a 的邻接面已经并入 b，vneighbors(b) 已覆盖；也已为旧 (a,x) 边失效（a 不再 alive）
    out_faces = [fverts[fi] for fi in range(len(faces)) if alive_f[fi]]
    out = np.array([[verts[x] for x in fv] for fv in out_faces], dtype=np.float64)
    return out, {"before": before, "after": int(len(out)), "ratio": round(1.0 - len(out) / max(1, before), 3)}


def _rot_from_axes(ax, ay, az) -> np.ndarray:
    return np.stack([ax, ay, az], axis=1)


def auto_orient(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """自动选摆向：候选方向 = 主轴/坐标轴，选包围盒 (Z 最小, 底面积最大) 的方向。"""
    verts = tris.reshape(-1, 3)
    c = verts.mean(axis=0)
    cov = np.cov((verts - c).T)
    w, v = np.linalg.eigh(cov)
    axes = [v[:, i] for i in range(3)] + [np.eye(3)[i] for i in range(3)]
    cands = []
    for a in axes:
        a = a / (np.linalg.norm(a) + 1e-12)
        # 生成以 a 为 Z 的正交基
        ref = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
        x = np.cross(ref, a)
        x /= np.linalg.norm(x) + 1e-12
        y = np.cross(a, x)
        for s in (1, -1):
            R = _rot_from_axes(x, y, a * s)
            p = (verts - c) @ R
            sz = p.max(axis=0) - p.min(axis=0)
            score = (sz[2], -(sz[0] * sz[1]))
            cands.append((score, R))
    cands.sort(key=lambda t: (round(t[0][0], 2), t[0][1]))
    bestR = cands[0][1]
    # 修正候选评分：选 Z 高度小且底面积大
    best = None
    for score, R in cands:
        p = (verts - c) @ R
        sz = p.max(axis=0) - p.min(axis=0)
        metric = sz[2] - 0.002 * (sz[0] * sz[1])
        if best is None or metric < best[0]:
            best = (metric, R)
    R = best[1]
    out = tris.copy()
    flat = ((out.reshape(-1, 3) - c) @ R)
    flat[:, 2] -= flat[:, 2].min()
    out = flat.reshape(-1, 3, 3)
    return out, R, {"rotation": [[round(float(x), 5) for x in row] for row in R]}


def translate_to_bed(tris: np.ndarray) -> np.ndarray:
    out = tris.copy()
    zmin = out.reshape(-1, 3)[:, 2].min()
    out[:, :, 2] -= zmin
    return out


def _ray_tri_hits(orig: np.ndarray, d: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Möller–Trumbore：单个射线起点/方向与全部三角求交，返回最近 t（无交=inf）。"""
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    pv = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    tv = orig - v0
    u = np.einsum("ij,ij->i", tv, pv) * inv
    qv = np.cross(tv, e1)
    v = np.einsum("j,ij->i", d, qv) * inv
    t = np.einsum("ij,ij->i", e2, qv) * inv
    hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6)
    if not hit.any():
        return np.inf
    return float(t[hit].min())


def wall_thickness(tris: np.ndarray, samples: int = 200) -> dict:
    """沿 -法线 方向从三角面内侧发射射线，估算壁厚分布。"""
    if len(tris) == 0:
        return {"ok": False}
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(nrm, axis=1) / 2.0
    nrm_u = nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    idxs = np.argsort(-area)[:max(1, min(samples, len(tris)))]
    vals = []
    for i in idxs:
        c = tris[i].mean(axis=0)
        d = -nrm_u[i]
        t = _ray_tri_hits(c + d * 1e-3, d, tris)
        if np.isfinite(t) and t < 1e4:
            vals.append(float(t + 1e-3))
    if not vals:
        return {"ok": False, "reason": "无法发射壁厚射线"}
    arr = np.array(vals)
    return {"ok": True, "samples": int(len(arr)), "min_mm": round(float(arr.min()), 2),
            "p10_mm": round(float(np.percentile(arr, 10)), 2), "median_mm": round(float(np.median(arr)), 2),
            "max_mm": round(float(arr.max()), 2)}


def support_hint(tris: np.ndarray) -> dict:
    """悬垂面积与支撑提示。"""
    if len(tris) == 0:
        return {"ok": False}
    zmin = tris.reshape(-1, 3)[:, 2].min()
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(cr, axis=1) / 2.0
    nz = cr[:, 2] / np.maximum(np.linalg.norm(cr, axis=1), 1e-12)
    cz = tris[:, :, 2].mean(axis=1)
    over = (nz < -0.707) & (cz > zmin + 0.5)
    oa = float(area[over].sum())
    ta = float(area.sum())
    return {"ok": True, "overhang_mm2": round(oa, 2), "total_mm2": round(ta, 2),
            "overhang_ratio": round(oa / max(ta, 1e-9), 4),
            "needs_support": bool(oa / max(ta, 1e-9) > 0.08),
            "tip": "悬垂面积超过 8%，建议添加支撑或调整摆向" if oa / max(ta, 1e-9) > 0.08 else "悬垂面积较小，可尝试无支撑打印"}


def process(tris: np.ndarray, ops: list[str], simplify_ratio: float = 0.5) -> tuple[np.ndarray, list[str]]:
    """按顺序执行处理步骤：repair | simplify | orient | bed。"""
    logs = []
    out = tris
    for op in ops:
        if op == "repair":
            out, info = repair(out)
            logs.append("修复：去退化 %d、去重复 %d、补洞 %d 面、法线翻转=%s" % (
                info["removed_degenerate"], info["removed_duplicate"], info["filled_triangles"],
                "是" if info["flipped_normals"] else "否"))
        elif op == "simplify":
            out, info = simplify(out, simplify_ratio)
            logs.append("简化：%d → %d 面" % (info["before"], info["after"]))
        elif op == "orient":
            out, _, _ = auto_orient(out)
            logs.append("自动摆向：按包围盒最小高度旋转")
            out = translate_to_bed(out)
            logs.append("平移到底面 Z=0")
        elif op == "bed":
            out = translate_to_bed(out)
            logs.append("平移到底面 Z=0")
    return out, logs
