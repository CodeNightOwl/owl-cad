# -*- coding: utf-8 -*-
"""拓扑优化（SIMP 最小柔度）与晶格/点阵填充（gyroid / diamond / schwarz / cubic）。"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

from . import fea

LATTICE_KINDS = {
    "gyroid": "Gyroid 三周期极小曲面",
    "diamond": "Diamond 金刚石曲面",
    "schwarz": "Schwarz P 曲面",
    "cubic": "正交杆系（立方点阵）",
}


def voxel_surface(active: np.ndarray, origin, h: float) -> np.ndarray:
    """由布尔体素场生成外表面三角网格 (N,3,3)，外法线朝外，顶点按网格对齐（可焊接为封闭流形）。"""
    act = np.asarray(active, dtype=bool)
    nx, ny, nz = act.shape
    pad = np.zeros((nx + 2, ny + 2, nz + 2), dtype=bool)
    pad[1:-1, 1:-1, 1:-1] = act
    org = np.asarray(origin, dtype=np.float64)

    def faces(mask, offs, order):
        ii = np.argwhere(mask)
        if len(ii) == 0:
            return np.zeros((0, 3, 3), dtype=np.float64)
        base = ii + np.array(offs, dtype=np.float64)
        corners = np.zeros((len(ii), 4, 3), dtype=np.float64)
        for c, (ox, oy, oz) in enumerate(order):
            corners[:, c, 0] = base[:, 0] + ox
            corners[:, c, 1] = base[:, 1] + oy
            corners[:, c, 2] = base[:, 2] + oz
        corners = corners * h + org
        t1 = np.stack([corners[:, 0], corners[:, 1], corners[:, 2]], axis=1)
        t2 = np.stack([corners[:, 0], corners[:, 2], corners[:, 3]], axis=1)
        return np.concatenate([t1, t2], axis=0)

    out = []
    # +x
    out.append(faces(act & ~pad[2:, 1:-1, 1:-1], (1, 0, 0), [(0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)]))
    # -x
    out.append(faces(act & ~pad[:-2, 1:-1, 1:-1], (0, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]))
    # +y
    out.append(faces(act & ~pad[1:-1, 2:, 1:-1], (0, 1, 0), [(0, 0, 0), (0, 0, 1), (1, 0, 1), (1, 0, 0)]))
    # -y
    out.append(faces(act & ~pad[1:-1, :-2, 1:-1], (0, 0, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]))
    # +z
    out.append(faces(act & ~pad[1:-1, 1:-1, 2:], (0, 0, 1), [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]))
    # -z
    out.append(faces(act & ~pad[1:-1, 1:-1, :-2], (0, 0, 0), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]))
    tris = np.concatenate(out, axis=0)
    return tris.astype(np.float64)


def simp(tris: np.ndarray, vol_frac: float = 0.4, material_key: str = "pla", fixed: str = "x-",
         load_face: str = "auto", force=(0, 0, -10), max_elems: int = 900, iterations: int = 18,
         penalty: float = 3.0, filter_r: float = 1.6, move: float = 0.2, cutoff: float = 0.5,
         gravity: float = 0.0) -> dict:
    """SIMP 拓扑优化：返回迭代历史、单元密度与按阈值提取的体素 STL 网格。"""
    if tris is None or len(tris) == 0:
        raise ValueError("空网格")
    mat = fea.material(material_key)
    E, nu = mat["E"], mat["nu"]
    vol_frac = float(vol_frac)
    if not (0.05 <= vol_frac <= 0.95):
        raise ValueError("目标体积分数需在 0.05–0.95 之间")
    iterations = max(2, min(60, int(iterations)))
    cutoff = min(0.95, max(0.05, float(cutoff)))
    f = fea._parse_load(force)
    f_mag = float(np.linalg.norm(f))
    if f_mag < 1e-9:
        raise ValueError("载荷不能为 0")
    largest_axis = int(np.argmax(np.abs(f)))
    if load_face in (None, "", "auto"):
        load_face = "xyz"[largest_axis] + ("+" if f[largest_axis] < 0 else "-")
    if fixed in (None, "", "auto"):
        ax = "xyz".index(load_face[0])
        fixed = "xyz"[ax] + ("-" if load_face[1] == "+" else "+")
    if fixed not in fea.FACES or load_face not in fea.FACES:
        raise ValueError("固定面/加载面无效")
    mesh = fea.voxelize(tris, max_elems=max_elems, max_dim=24)
    ne = len(mesh["elems"])
    nn = len(mesh["nodes"])
    ndof = 3 * nn
    h = mesh["h"]
    # 过滤矩阵（半径 filter_r*h，线性衰减）
    centers = mesh["centers"]
    r = max(float(filter_r), 0.5) * h
    tree = cKDTree(centers)
    pairs = tree.query_ball_point(centers, r)
    rows, cols, wv = [], [], []
    for i, js in enumerate(pairs):
        for j in js:
            d = float(np.linalg.norm(centers[i] - centers[j]))
            w = r - d
            if w > 0:
                rows.append(i)
                cols.append(j)
                wv.append(w)
    W = np.zeros((ne, ne))
    W[rows, cols] = wv
    H = W / np.maximum(W.sum(axis=1, keepdims=True), 1e-12)
    HT = H.T
    # 载荷
    F = np.zeros(ndof)
    ln = fea._face_nodes(mesh, load_face)
    Fv = f / float(len(ln))
    for c in range(3):
        F[3 * ln + c] += Fv[c]
    fnodes = fea._face_nodes(mesh, fixed)
    fixed_dofs = np.unique(np.concatenate([3 * fnodes + c for c in range(3)]))
    free = np.setdiff1d(np.arange(ndof), fixed_dofs)
    if len(free) == 0:
        raise ValueError("所有节点均被约束，无法优化")
    # 单元自由度与未缩放单刚
    dofs = np.zeros((ne, 24), dtype=np.int64)
    for a in range(8):
        for c in range(3):
            dofs[:, 3 * a + c] = 3 * mesh["elems"][:, a] + c
    Ke0 = fea.ke_unit(nu) * (E * h / 2.0)
    p = float(penalty)
    Emin = 1e-4
    x = np.full(ne, vol_frac, dtype=np.float64)
    vtarget = vol_frac * ne
    history = []
    comp = 0.0
    for it in range(iterations):
        xf = H @ x
        scale = Emin + (1.0 - Emin) * np.power(np.maximum(xf, 1e-9), p)
        K = fea._assemble_K(mesh, E, nu, density=scale)
        Kff = K[free][:, free].tocsc()
        try:
            uf = fea.spsolve(Kff, F[free])
        except Exception as e:  # noqa: BLE001
            raise ValueError("拓扑优化求解失败：%s" % str(e)[:100])
        if not np.all(np.isfinite(uf)):
            raise ValueError("拓扑优化求解失败：刚度阵奇异（约束或载荷面设置不当）")
        u = np.zeros(ndof)
        u[free] = uf
        ue = u[dofs]                                   # (ne,24)
        ce = np.einsum("ei,ij,ej->e", ue, Ke0, ue)     # 单位密度单元应变能
        comp = float(np.sum(np.power(np.maximum(xf, 1e-9), p) * ce))
        dc = -p * np.power(np.maximum(xf, 1e-9), p - 1.0) * ce
        dc = HT @ dc                                   # 过滤链式法则
        history.append({"iter": it + 1, "compliance": round(comp, 4), "max_vm": round(float(np.max(ce)), 4),
                        "vol": round(float(x.mean()), 4)})
        # OC 更新（二分 λ）
        l1, l2 = 0.0, 1e9
        dcf = dc / np.maximum(1e-30, np.abs(dc).max())
        xnew = x.copy()
        for _ in range(60):
            lam = 0.5 * (l1 + l2)
            B = -dcf / max(lam, 1e-30)
            cand = x * np.sqrt(np.maximum(B, 0.0))
            cand = np.maximum(np.clip(cand, 0.0, 1.0), x - move)
            cand = np.minimum(np.maximum(cand, 0.0), np.minimum(x + move, 1.0))
            if cand.sum() > vtarget:
                l1 = lam
            else:
                l2 = lam
            xnew = cand
        x = xnew
    xf = H @ x
    active = np.zeros((mesh["nx"], mesh["ny"], mesh["nz"]), dtype=bool)
    solid = xf >= cutoff
    idx = mesh["idx"]
    active[idx[solid, 0], idx[solid, 1], idx[solid, 2]] = True
    out_tris = voxel_surface(active, mesh["bmin"], h)
    voxels = [{"i": int(idx[e, 0]), "j": int(idx[e, 1]), "k": int(idx[e, 2]), "d": round(float(xf[e]), 3)}
              for e in range(ne)]
    # 最终质量与体积
    vol_final = float(active.sum()) * (h ** 3)
    return {
        "ok": True, "vol_frac": vol_frac, "cutoff": cutoff, "iterations": iterations,
        "material": {"key": mat["key"], "name": mat["name"], "E": E, "yield": mat["yield"]},
        "fixed": fixed, "load_face": load_face, "force": [round(float(v), 3) for v in f],
        "mesh": {"elements": ne, "nodes": nn, "h": round(h, 3), "grid": [mesh["nx"], mesh["ny"], mesh["nz"]],
                 "bmin": [round(float(v), 2) for v in mesh["bmin"]], "bmax": [round(float(v), 2) for v in mesh["bmax"]]},
        "history": history,
        "voxels": voxels, "solid_elements": int(active.sum()), "volume_mm3": round(vol_final, 2),
        "_density": xf, "tris": out_tris, "tri_count": int(len(out_tris)),
        "note": "SIMP 结果为设计概念参考：密度≥%.2f 的体素已提取为灰色实体网格，可继续做 DFM/打印检查" % cutoff,
    }


def _lattice_field(kind: str, x: np.ndarray, y: np.ndarray, z: np.ndarray, cell: float, thick: float):
    k = 2.0 * math.pi / cell
    kx, ky, kz = k * x, k * y, k * z
    if kind == "gyroid":
        g = np.sin(kx) * np.cos(ky) + np.sin(ky) * np.cos(kz) + np.sin(kz) * np.cos(kx)
        return np.abs(g), thick * 1.6
    if kind == "diamond":
        g = (np.sin(kx) * np.sin(ky) * np.sin(kz) + np.sin(kx) * np.cos(ky) * np.cos(kz)
             + np.cos(kx) * np.sin(ky) * np.cos(kz) + np.cos(kx) * np.cos(ky) * np.sin(kz))
        return np.abs(g), thick * 1.6
    if kind == "schwarz":
        g = np.cos(kx) + np.cos(ky) + np.cos(kz)
        return np.abs(g), thick * 1.2
    if kind == "cubic":
        w = np.minimum(np.mod(x, cell), cell - np.mod(x, cell))
        wy = np.minimum(np.mod(y, cell), cell - np.mod(y, cell))
        wz = np.minimum(np.mod(z, cell), cell - np.mod(z, cell))
        # 三向正交杆：任一方向靠近网格线即为实体（粗杆近似，按半厚度截断）
        d = np.minimum(np.minimum(w, wy), wz)
        return d, thick * 0.5
    raise ValueError("未知晶格类型：%s（可选 %s）" % (kind, "/".join(LATTICE_KINDS.keys())))


def lattice(tris: np.ndarray, kind: str = "gyroid", cell: float = 12.0, thickness: float = 1.5,
            max_dim: int = 44, max_tris: int = 160000) -> dict:
    """用晶格/点阵（与实体求交）填充模型，返回体素化后的三角网格。"""
    if tris is None or len(tris) == 0:
        raise ValueError("空网格")
    kind = (kind or "gyroid").strip().lower()
    if kind not in LATTICE_KINDS:
        raise ValueError("未知晶格类型：%s（可选 %s）" % (kind, "/".join(LATTICE_KINDS.keys())))
    cell = float(cell)
    thickness = float(thickness)
    if not (1.0 <= cell <= 200.0):
        raise ValueError("晶胞尺寸需在 1–200 mm 之间")
    if not (0.2 <= thickness <= 20.0):
        raise ValueError("杆径/壁厚需在 0.2–20 mm 之间")
    flat = tris.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    size = bmax - bmin
    max_dim = max(16, min(64, int(max_dim)))
    n = max(8, int(round(cell / max(0.6, thickness * 0.35))))   # 每晶胞采样数
    n = min(n, 24)
    v = cell / float(n)
    dims = [max(1, int(math.ceil(size[i] / v))) for i in range(3)]
    while max(dims) > max_dim:
        v *= 1.08
        dims = [max(1, int(math.ceil(size[i] / v))) for i in range(3)]
    nx, ny, nz = dims
    xs = bmin[0] + (np.arange(nx) + 0.5) * v
    ys = bmin[1] + (np.arange(ny) + 0.5) * v
    zs = bmin[2] + (np.arange(nz) + 0.5) * v
    from . import assembly
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    pts = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1)
    inside = assembly._inside_mask(pts, tris).reshape(nx, ny, nz)
    if not inside.any():
        raise ValueError("模型体素化失败：无内部体素")
    d, lim = _lattice_field(kind, gx, gy, gz, cell, thickness)
    act = inside & (d < lim)
    if not act.any():
        raise ValueError("晶格参数过细：当前晶胞/杆径下未生成实体，请增大杆径或减小晶胞")
    out_tris = voxel_surface(act, bmin, v)
    truncated = False
    if len(out_tris) > max_tris:
        # 面数过多：随机保留最近邻降采样不允许 → 直接等距抽稀会把表面打碎，改为直接拒绝并提示
        raise ValueError("晶格面数过多（>%d），请增大最小采样/晶胞尺寸或减小模型尺寸" % max_tris)
    return {
        "ok": True, "kind": kind, "kind_name": LATTICE_KINDS[kind], "cell": cell, "thickness": thickness,
        "voxel": round(v, 3), "grid": [nx, ny, nz], "solid_frac": round(float(act.sum()) / max(1, int(inside.sum())), 4),
        "solid_voxels": int(act.sum()), "volume_mm3": round(float(act.sum()) * v ** 3, 2),
        "tri_count": int(len(out_tris)), "tris": out_tris, "truncated": truncated,
        "bmin": [round(float(x), 2) for x in bmin], "bmax": [round(float(x), 2) for x in bmax],
    }
