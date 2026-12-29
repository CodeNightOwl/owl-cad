# -*- coding: utf-8 -*-
"""3D 打印助手：24 朝向摆向评分（悬垂/底接触/高度/支撑估计）、本机切片器探测与调用、耗材与时间估算。"""
from __future__ import annotations

import itertools
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import mesh_adv


def rotations24() -> list[np.ndarray]:
    """立方体 24 个正旋转（行列式 +1 的带符号置换矩阵）。"""
    out = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            R = np.zeros((3, 3))
            for i, (j, s) in enumerate(zip(perm, signs)):
                R[i, j] = s
            if np.linalg.det(R) > 0.5:
                out.append(R)
    return out


_ROTS = rotations24()


def _eval_pose(rt: np.ndarray) -> dict:
    """rt: 已旋转并平移到 Z=0 的三角网格。"""
    cr = np.cross(rt[:, 1] - rt[:, 0], rt[:, 2] - rt[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    area = ln / 2.0
    nz = cr[:, 2] / np.maximum(ln, 1e-12)
    cz = rt[:, :, 2].mean(axis=1)
    flat = rt.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    size = bmax - bmin
    height = float(size[2])
    total = float(area.sum()) or 1.0
    over = (nz < -0.7071) & (cz > 0.6)
    oa = float(area[over].sum())
    contact = (nz < -0.95) & (cz < 0.35)
    ca = float(area[contact].sum())
    # 支撑高度估计：悬垂面到平台的加权平均高度
    sup_h = float((area[over] * cz[over]).sum() / oa) if oa > 0 else 0.0
    foot = float(size[0] * size[1]) or 1.0
    maxdim = float(max(size[0], size[1], size[2], 1e-6))
    over_ratio = oa / total
    contact_ratio = ca / foot
    # 综合评分（越低越好）：悬垂为主，其次高度、底接触、足迹
    score = 3.0 * over_ratio + 0.8 * (height / maxdim) + 0.25 * (1.0 - min(1.0, contact_ratio)) + 0.15 * (foot / (maxdim * maxdim + 1e-9))
    return {"score": round(float(score), 4), "height": round(height, 2), "overhang_area": round(oa, 1),
            "overhang_ratio": round(over_ratio, 4), "contact_area": round(ca, 1),
            "support_height": round(sup_h, 2), "footprint": round(foot, 1),
            "size": [round(float(x), 2) for x in size]}


def orient_analysis(tris: np.ndarray, limit: int = 24) -> dict:
    if tris is None or len(tris) == 0:
        return {"ok": False, "error": "空网格"}
    flat = tris.reshape(-1, 3)
    c = (flat.min(axis=0) + flat.max(axis=0)) / 2.0
    rows = []
    for idx, R in enumerate(_ROTS):
        p = (tris - c) @ R.T
        p[:, :, 2] -= p[:, :, 2].min()
        ev = _eval_pose(p)
        ev["index"] = idx
        ev["rotation"] = [[int(round(float(x))) for x in row] for row in R]
        rows.append(ev)
    rows.sort(key=lambda r: (r["score"], r["support_height"], r["height"]))
    best = rows[0]
    R = np.array(best["rotation"], dtype=np.float64)
    p = (tris - c) @ R.T
    p[:, :, 2] -= p[:, :, 2].min()
    return {"ok": True, "candidates": rows[:max(1, min(limit, len(rows)))], "best": best,
            "best_tris": p, "center": c}


def best_pose(tris: np.ndarray) -> tuple[np.ndarray, dict]:
    r = orient_analysis(tris)
    if not r.get("ok"):
        return tris, {}
    return r["best_tris"], r["best"]


# ─────────────────────────── 切片器探测与调用 ───────────────────────────

_SLICERS = [
    ("OrcaSlicer", ["orca-slicer", "OrcaSlicer", "orca_slicer"]),
    ("PrusaSlicer", ["prusa-slicer", "PrusaSlicer", "prusaslicer"]),
    ("Bambu Studio", ["bambu-studio", "BambuStudio", "bambustudio"]),
    ("SuperSlicer", ["superslicer", "SuperSlicer"]),
    ("CuraEngine", ["CuraEngine"]),
]


def find_slicers() -> list[dict]:
    found = []
    for name, bins in _SLICERS:
        for b in bins:
            exe = shutil.which(b)
            if exe:
                found.append({"name": name, "path": exe})
                break
    return found


def _parse_gcode(text: str, filament_d: float = 1.75) -> dict:
    """从切片 G-code 注释/指令中估算耗时与耗材。"""
    time_s = None
    fil_mm = None
    weight_g = None
    for line in text.splitlines():
        low = line.lower()
        m = re.search(r"estimated printing time.*?=\s*(.+)$", low)
        if m and time_s is None:
            t = 0.0
            for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", m.group(1)):
                t += float(num) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
            if t > 0:
                time_s = t
        m = re.search(r";\s*time:\s*(\d+(?:\.\d+)?)", low)
        if m and time_s is None:
            time_s = float(m.group(1))
        m = re.search(r"filament used \[mm\]\s*=\s*([\d.]+)", low)
        if m and fil_mm is None:
            fil_mm = float(m.group(1))
        m = re.search(r"filament used \[g\]\s*=\s*([\d.]+)", low)
        if m and weight_g is None:
            weight_g = float(m.group(1))
        m = re.search(r";\s*filament used:\s*([\d.]+)\s*m\b", low)
        if m and fil_mm is None:
            fil_mm = float(m.group(1)) * 1000.0
    # 没有注释时按挤出量估算
    if fil_mm is None:
        e = 0.0
        abs_e = False
        for line in text.splitlines():
            if line.startswith("M82"):
                abs_e = True
            elif line.startswith("M83"):
                abs_e = False
            elif line.startswith(("G1 ", "G0 ", "G1\t", "G0\t")):
                m = re.search(r"[Ee]([-+]?\d*\.?\d+)", line)
                if m:
                    val = float(m.group(1))
                    if abs_e:
                        if val > e:
                            e += val - e
                    else:
                        e += max(0.0, val)
        fil_mm = e
    vol_mm3 = math.pi * (filament_d / 2.0) ** 2 * (fil_mm or 0.0)
    if weight_g is None:
        weight_g = vol_mm3 / 1000.0 * 1.24
    if time_s is None:
        # 粗估：按 60mm/s 有效速度 + 换层/回抽开销
        moves = len([ln for ln in text.splitlines() if ln.startswith(("G1 ", "G0 "))])
        length = 0.0
        x = y = None
        for line in text.splitlines():
            if not line.startswith(("G1 ", "G0 ")):
                continue
            mx = re.search(r"X([-+]?\d*\.?\d+)", line)
            my = re.search(r"Y([-+]?\d*\.?\d+)", line)
            if mx:
                nx = float(mx.group(1))
                if x is not None and my:
                    ny = float(my.group(1))
                    length += math.hypot(nx - x, ny - y)
                x = nx
            if my:
                y = float(my.group(1))
        time_s = length / 55.0 + moves * 0.02
    return {"time_s": round(float(time_s or 0), 1), "filament_mm": round(float(fil_mm or 0), 1),
            "filament_m": round(float(fil_mm or 0) / 1000.0, 3), "weight_g": round(float(weight_g or 0), 2),
            "volume_cm3": round(float(vol_mm3) / 1000.0, 2)}


def slice_stl(stl_path: str, slicer_name: str | None = None, timeout: int = 150) -> dict:
    found = find_slicers()
    if not found:
        return {"ok": False, "available": [], "reason": "服务器未安装命令行切片软件（支持 OrcaSlicer / PrusaSlicer / Bambu Studio / SuperSlicer / CuraEngine），"
                                                         "已返回摆向、悬垂与耗材估算；安装切片器后服务器可直接切片并回传耗时/耗材。"}
    pick = None
    for f in found:
        if slicer_name and f["name"].lower() == str(slicer_name).lower():
            pick = f
            break
    pick = pick or found[0]
    exe = pick["path"]
    with tempfile.TemporaryDirectory(prefix="owl_slice_") as td:
        out = os.path.join(td, "out.gcode")
        low = exe.lower()
        if "curaengine" in low:
            cmd = [exe, "slice", "-l", stl_path, "-o", out]
        else:
            cmd = [exe, "--export-gcode", "--output", out, stl_path]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=td,
                               encoding="utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "available": [f["name"] for f in found], "slicer": pick["name"],
                    "reason": "切片器调用失败：%s" % str(e)[:160]}
        if not os.path.isfile(out) or os.path.getsize(out) < 50:
            tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()[-3:]
            return {"ok": False, "available": [f["name"] for f in found], "slicer": pick["name"],
                    "reason": "切片器未生成 G-code（可能缺少打印机配置）：%s" % " | ".join(tail)[:200]}
        text = Path(out).read_text(encoding="utf-8", errors="replace")
        est = _parse_gcode(text)
        layers = len(re.findall(r"^;LAYER_CHANGE|^;LAYER:", text, flags=re.M))
        est.update({"ok": True, "slicer": pick["name"], "available": [f["name"] for f in found],
                    "gcode_kb": round(os.path.getsize(out) / 1024.0, 1), "layers": layers})
        return est
