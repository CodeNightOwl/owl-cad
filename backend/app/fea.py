# -*- coding: utf-8 -*-
"""轻量线弹性有限元：体素化 8 节点六面体单元（2×2×2 高斯积分刚度阵）+ 稀疏求解，
输出位移、von Mises 应力、安全系数与逐体素结果（供热力图显示）。"""
from __future__ import annotations

import math

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

from . import assembly

# 常用工程材料：E(MPa), nu, 屈服强度(MPa), 密度(kg/m³)
MATERIALS = {
    "pla": {"name": "PLA", "kind": "plastic", "E": 3500.0, "nu": 0.36, "yield": 50.0, "rho": 1240.0},
    "abs": {"name": "ABS", "kind": "plastic", "E": 2200.0, "nu": 0.35, "yield": 40.0, "rho": 1040.0},
    "petg": {"name": "PETG", "kind": "plastic", "E": 2100.0, "nu": 0.38, "yield": 50.0, "rho": 1270.0},
    "nylon": {"name": "PA66", "kind": "plastic", "E": 1700.0, "nu": 0.39, "yield": 45.0, "rho": 1140.0},
    "resin": {"name": "光敏树脂", "kind": "plastic", "E": 2800.0, "nu": 0.35, "yield": 60.0, "rho": 1180.0},
    "al6061": {"name": "6061-T6 铝合金", "kind": "metal", "E": 69000.0, "nu": 0.33, "yield": 240.0, "rho": 2700.0},
    "al7075": {"name": "7075-T6 铝合金", "kind": "metal", "E": 71000.0, "nu": 0.33, "yield": 505.0, "rho": 2810.0},
    "steel": {"name": "Q235 碳钢", "kind": "metal", "E": 206000.0, "nu": 0.30, "yield": 235.0, "rho": 7850.0},
    "steel304": {"name": "304 不锈钢", "kind": "metal", "E": 193000.0, "nu": 0.29, "yield": 205.0, "rho": 7930.0},
    "ti6al4v": {"name": "TC4 钛合金", "kind": "metal", "E": 114000.0, "nu": 0.34, "yield": 830.0, "rho": 4430.0},
}
FACES = ("x-", "x+", "y-", "y+", "z-", "z+")

# 8 节点自然坐标（ξ,η,ζ）
_XI = np.array([-1, 1, 1, -1, -1, 1, 1, -1], dtype=np.float64)
_ETA = np.array([-1, -1, 1, 1, -1, -1, 1, 1], dtype=np.float64)
_ZETA = np.array([-1, -1, -1, -1, 1, 1, 1, 1], dtype=np.float64)
_OFFS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


def material(key: str) -> dict:
    k = str(key or "pla").strip().lower()
    if k in MATERIALS:
        return dict(MATERIALS[k], key=k)
    for kk, v in MATERIALS.items():
        if v["name"].lower() == k:
            return dict(v, key=kk)
    return dict(MATERIALS["pla"], key="pla")


_D0_CACHE: dict[float, np.ndarray] = {}


def _d0(nu: float) -> np.ndarray:
    """单位弹性模量 E=1 的各向同性弹性矩阵 D0，以及应力系数。"""
    key = round(nu, 4)
    if key not in _D0_CACHE:
        c = 1.0 / ((1 + nu) * (1 - 2 * nu))
        D = c * np.array([
            [1 - nu, nu, nu, 0, 0, 0],
            [nu, 1 - nu, nu, 0, 0, 0],
            [nu, nu, 1 - nu, 0, 0, 0],
            [0, 0, 0, (1 - 2 * nu) / 2, 0, 0],
            [0, 0, 0, 0, (1 - 2 * nu) / 2, 0],
            [0, 0, 0, 0, 0, (1 - 2 * nu) / 2],
        ])
        _D0_CACHE[key] = D
    return _D0_CACHE[key]


def _b_nat(xi: float, eta: float, zeta: float) -> np.ndarray:
    """自然坐标下的应变-位移矩阵 B_nat (6×24)。"""
    B = np.zeros((6, 24))
    for a in range(8):
        dxi = 0.125 * _XI[a] * (1 + _ETA[a] * eta) * (1 + _ZETA[a] * zeta)
        deta = 0.125 * _ETA[a] * (1 + _XI[a] * xi) * (1 + _ZETA[a] * zeta)
        dzeta = 0.125 * _ZETA[a] * (1 + _XI[a] * xi) * (1 + _ETA[a] * eta)
        c = 3 * a
        B[0, c] = dxi
        B[1, c + 1] = deta
        B[2, c + 2] = dzeta
        B[3, c] = deta
        B[3, c + 1] = dxi
        B[4, c + 1] = dzeta
        B[4, c + 2] = deta
        B[5, c] = dzeta
        B[5, c + 2] = dxi
    return B


_KE_CACHE: dict[float, np.ndarray] = {}


def ke_unit(nu: float) -> np.ndarray:
    """单位立方体单元（E=1, h=1）的 24×24 刚度阵（2×2×2 高斯积分）。"""
    key = round(nu, 4)
    if key not in _KE_CACHE:
        D0 = _d0(nu)
        g = 1.0 / math.sqrt(3.0)
        K = np.zeros((24, 24))
        for xi in (-g, g):
            for eta in (-g, g):
                for zeta in (-g, g):
                    # 雅可比行列式 = 1（自然坐标到单位立方体体积 8）
                    B = _b_nat(xi, eta, zeta)
                    K += B.T @ D0 @ B
        # 对边长 h 的实际单元：B_phys=(2/h)B_nat，dV=(h/2)³ dξdηdζ，
        # Ke = E * (4/h²)(h/2)³ Σ = E*(h/2) * ke_unit
        _KE_CACHE[key] = K
    return _KE_CACHE[key]


def voxelize(tris: np.ndarray, max_elems: int = 1200, max_dim: int = 36) -> dict:
    """把封闭网格体素化为规则六面体单元，返回网格拓扑。"""
    flat = tris.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    size = bmax - bmin
    if float(np.prod(np.maximum(size, 1e-6))) <= 0:
        raise ValueError("模型尺寸无效")
    max_elems = max(60, min(5000, int(max_elems)))
    h = (float(np.prod(np.maximum(size, 1e-3))) / max_elems) ** (1.0 / 3.0)
    nx = ny = nz = 1
    for _ in range(12):
        nx = max(1, int(math.ceil(size[0] / h - 1e-9)))
        ny = max(1, int(math.ceil(size[1] / h - 1e-9)))
        nz = max(1, int(math.ceil(size[2] / h - 1e-9)))
        if max(nx, ny, nz) > max_dim:
            h *= max(nx, ny, nz) / float(max_dim) + 0.02
            continue
        if nx * ny * nz <= max_elems * 1.6:
            break
        h *= (nx * ny * nz / float(max_elems)) ** (1.0 / 3.0) * 1.02
    # 体素中心
    cx = bmin[0] + (np.arange(nx) + 0.5) * h
    cy = bmin[1] + (np.arange(ny) + 0.5) * h
    cz = bmin[2] + (np.arange(nz) + 0.5) * h
    gx, gy, gz = np.meshgrid(cx, cy, cz, indexing="ij")
    pts = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1)
    inside = assembly._inside_mask(pts, tris)
    active = inside.reshape(nx, ny, nz)
    idx = np.argwhere(active)
    if len(idx) == 0:
        raise ValueError("体素化失败：模型无内部体素（可能过薄或不是封闭实体）")
    # 节点编号 (0..nx, 0..ny, 0..nz)
    nid = lambda i, j, k: i * (ny + 1) * (nz + 1) + j * (nz + 1) + k  # noqa: E731
    elems = np.zeros((len(idx), 8), dtype=np.int64)
    for a, (ox, oy, oz) in enumerate(_OFFS):
        elems[:, a] = nid(idx[:, 0] + ox, idx[:, 1] + oy, idx[:, 2] + oz)
    used = np.unique(elems)
    remap = -np.ones((nx + 1) * (ny + 1) * (nz + 1), dtype=np.int64)
    remap[used] = np.arange(len(used))
    elems = remap[elems]
    # 节点坐标
    ui = used // ((ny + 1) * (nz + 1))
    uj = (used // (nz + 1)) % (ny + 1)
    uk = used % (nz + 1)
    nodes = np.stack([bmin[0] + ui * h, bmin[1] + uj * h, bmin[2] + uk * h], axis=1)
    node_ijk = np.stack([ui, uj, uk], axis=1)
    centers = np.stack([bmin[0] + (idx[:, 0] + 0.5) * h, bmin[1] + (idx[:, 1] + 0.5) * h,
                        bmin[2] + (idx[:, 2] + 0.5) * h], axis=1)
    return {"h": float(h), "nx": nx, "ny": ny, "nz": nz, "bmin": bmin, "bmax": bmax, "idx": idx,
            "active": active, "elems": elems, "nodes": nodes, "node_ijk": node_ijk, "centers": centers,
            "bgrid": np.array([nx, ny, nz])}


def _face_nodes(mesh: dict, face: str) -> np.ndarray:
    """返回指定坐标面（x-/x+/...）上的节点编号。"""
    ni = mesh["node_ijk"]
    axis = "xyz".index(face[0])
    if face[1] == "-":
        val = int(ni[:, axis].min())
    else:
        val = int(ni[:, axis].max())
    return np.where(ni[:, axis] == val)[0]


def _assemble_K(mesh: dict, E: float, nu: float, density: np.ndarray | None = None) -> sparse.csc_matrix:
    """组装全局刚度阵；density 为每个单元的刚度缩放（SIMP 拓扑优化用，默认全 1）。"""
    elems = mesh["elems"]
    ne = len(elems)
    h = mesh["h"]
    Ke = ke_unit(nu) * (E * h / 2.0)
    scale = np.ones(ne) if density is None else np.asarray(density, dtype=np.float64)
    vals = (Ke[None, :, :] * scale[:, None, None]).reshape(-1)
    dofs = np.zeros((ne, 24), dtype=np.int64)
    for a in range(8):
        for c in range(3):
            dofs[:, 3 * a + c] = 3 * elems[:, a] + c
    rows = np.repeat(dofs, 24, axis=1).reshape(-1)
    cols = np.tile(dofs, (1, 24)).reshape(-1)
    ndof = 3 * len(mesh["nodes"])
    K = sparse.coo_matrix((vals, (rows, cols)), shape=(ndof, ndof)).tocsc()
    return K


def _element_stress(mesh: dict, u: np.ndarray, E: float, nu: float) -> tuple[np.ndarray, np.ndarray]:
    """单元中心应力 (ne,6) 与 von Mises (ne,)。"""
    D0 = _d0(nu)
    B = _b_nat(0.0, 0.0, 0.0) * (2.0 / mesh["h"])
    elems = mesh["elems"]
    dofs = np.zeros((len(elems), 24), dtype=np.int64)
    for a in range(8):
        for c in range(3):
            dofs[:, 3 * a + c] = 3 * elems[:, a] + c
    ue = u[dofs]                                  # (ne,24)
    strain = ue @ B.T                             # (ne,6)
    stress = (strain @ D0.T) * E                  # (ne,6)
    sx, sy, sz, txy, tyz, tzx = [stress[:, i] for i in range(6)]
    vm = np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3.0 * (txy ** 2 + tyz ** 2 + tzx ** 2))
    return stress, vm


def _parse_load(force) -> np.ndarray:
    if isinstance(force, (int, float)):
        return np.array([0.0, 0.0, -float(force)])
    f = [float(x or 0) for x in (force or [0, 0, -10])[:3]]
    while len(f) < 3:
        f.append(0.0)
    return np.array(f)


def analyze(tris: np.ndarray, material_key: str = "pla", fixed: str = "auto", load_face: str = "auto",
            force=(0, 0, -10), max_elems: int = 1200, gravity: float = 0.0, custom_E: float | None = None,
            custom_nu: float | None = None) -> dict:
    """静力学分析。fixed/load_face 取 x-/x+/y-/y+/z-/z+/auto；force 为总力 (Fx,Fy,Fz) N；
    gravity>0 时叠加自重（按材料密度，倍数 g）。"""
    if tris is None or len(tris) == 0:
        raise ValueError("空网格")
    mat = material(material_key)
    E = float(custom_E) if custom_E else mat["E"]
    nu = float(custom_nu) if custom_nu else mat["nu"]
    if E <= 0 or not (0.0 < nu < 0.49):
        raise ValueError("材料参数无效（E>0，0<ν<0.49）")
    f = _parse_load(force)
    f_mag = float(np.linalg.norm(f))
    if f_mag < 1e-9:
        raise ValueError("载荷不能为 0")
    largest_axis = int(np.argmax(np.abs(f)))
    auto_load = "xyz"[largest_axis] + ("+" if f[largest_axis] < 0 else "-")
    if load_face in (None, "", "auto"):
        load_face = auto_load
    if fixed in (None, "", "auto"):
        # 固定与加载相对的另一个面
        ax = "xyz".index(load_face[0])
        fixed = "xyz"[ax] + ("-" if load_face[1] == "+" else "+")
    if fixed not in FACES:
        raise ValueError("固定面无效：%s" % fixed)
    if load_face not in FACES:
        raise ValueError("加载面无效：%s" % load_face)
    mesh = voxelize(tris, max_elems=max_elems)
    ne = len(mesh["elems"])
    nn = len(mesh["nodes"])
    ndof = 3 * nn
    K = _assemble_K(mesh, E, nu)
    F = np.zeros(ndof)
    ln = _face_nodes(mesh, load_face)
    if len(ln) == 0:
        raise ValueError("加载面上没有节点")
    # 加载面可能整面贴合固定面（薄片单层单元）→ 用分布节点
    Fv = f / float(len(ln))
    for c in range(3):
        F[3 * ln + c] += Fv[c]
    # 自重：按单元体积 * 密度，平均分到 8 个节点
    if gravity and gravity > 0:
        vol = mesh["h"] ** 3
        el_mass = mat["rho"] * vol * 1e-9          # kg
        g_f = el_mass * 9.81 * float(gravity)      # N，方向 -Z
        fn = -g_f / 8.0
        for a in range(8):
            np.add.at(F, 3 * mesh["elems"][:, a] + 2, fn)
    fnodes = _face_nodes(mesh, fixed)
    fixed_dofs = np.concatenate([3 * fnodes + c for c in range(3)])
    fixed_dofs = np.unique(fixed_dofs)
    free = np.setdiff1d(np.arange(ndof), fixed_dofs)
    if len(free) == 0:
        raise ValueError("所有节点均被约束，无法求解")
    Kff = K[free][:, free]
    Ff = F[free]
    try:
        uf = spsolve(Kff.tocsc(), Ff)
    except Exception as e:  # noqa: BLE001
        raise ValueError("有限元求解失败：%s" % str(e)[:120])
    if not np.all(np.isfinite(uf)):
        raise ValueError("有限元求解失败：刚度阵奇异（约束不足或模型不连通）")
    u = np.zeros(ndof)
    u[free] = uf
    U = u.reshape(-1, 3)
    umag = np.linalg.norm(U, axis=1)
    imax = int(np.argmax(umag))
    stress, vm = _element_stress(mesh, u, E, nu)
    imax_vm = int(np.argmax(vm))
    max_vm = float(vm[imax_vm])
    max_disp = float(umag[imax])
    yld = float(mat["yield"])
    sf = yld / max_vm if max_vm > 1e-12 else float("inf")
    if not math.isfinite(sf):
        sf = 999.0
    # 载荷方向 / 固定面选取提示
    warnings = []
    is_plastic = mat.get("kind") == "plastic"
    if is_plastic:
        warnings.append("塑料件为线弹性近似：忽略蠕变、温度与各向异性，结果仅供结构趋势参考")
    if load_face[0] == fixed[0] and load_face[1] != fixed[1] and mesh["bgrid"]["xyz".index(load_face[0])] == 1:
        warnings.append("模型在受力方向仅 1 层单元（薄板/薄壁）：弯曲刚度被高估，建议增大网格或按实体理解")
    if sf < 1.0:
        verdict = "不通过：最大应力超过材料屈服强度"
    elif sf < 1.5:
        verdict = "临界：安全系数偏低（<1.5）"
    elif sf < 2.5:
        verdict = "可用：安全系数一般（1.5–2.5），注意载荷波动"
    else:
        verdict = "安全：安全系数 ≥ 2.5"
    vox = []
    for e in range(ne):
        i, j, k = [int(x) for x in mesh["idx"][e]]
        vox.append({"i": i, "j": j, "k": k, "vm": round(float(vm[e]), 3), "u": round(float(np.linalg.norm(U[mesh["elems"][e]].mean(axis=0))), 5)})
    # 色标区间（0~max_vm 的 8 档）
    return {
        "ok": True, "material": {"key": mat["key"], "name": mat["name"], "E": E, "nu": nu, "yield": yld, "rho": mat["rho"]},
        "mesh": {"elements": ne, "nodes": nn, "h": round(mesh["h"], 3), "grid": [mesh["nx"], mesh["ny"], mesh["nz"]],
                 "bmin": [round(float(x), 2) for x in mesh["bmin"]], "bmax": [round(float(x), 2) for x in mesh["bmax"]]},
        "fixed": fixed, "load_face": load_face, "force": [round(float(x), 3) for x in f], "gravity": float(gravity or 0),
        "max_disp": round(max_disp, 5), "max_disp_node": [round(float(x), 2) for x in mesh["nodes"][imax]],
        "max_vm_mpa": round(max_vm, 3), "max_vm_center": [round(float(x), 2) for x in mesh["centers"][imax_vm]],
        "safety_factor": round(sf, 3), "verdict": verdict, "warnings": warnings,
        "vm_hist": [int(x) for x in np.histogram(vm, bins=8, range=(0, max(max_vm, 1e-9)))[0]],
        "reaction": [round(float(x), 3) for x in (-F[fixed_dofs].reshape(-1, 3).sum(axis=0))],
        "voxels": vox,
    }


def optimize(tris: np.ndarray, vol_frac: float = 0.4, material_key: str = "pla", fixed: str = "x-",
             load_face: str = "auto", force=(0, 0, -10), max_elems: int = 900, iterations: int = 18,
             penalty: float = 3.0, filter_r: float = 1.6) -> dict:
    """SIMP 拓扑优化（最小柔度），返回密度场与过滤后的密度 STL 体素。"""
    from . import topopt
    return topopt.simp(tris, vol_frac=vol_frac, material_key=material_key, fixed=fixed, load_face=load_face,
                       force=force, max_elems=max_elems, iterations=iterations, penalty=penalty, filter_r=filter_r)
