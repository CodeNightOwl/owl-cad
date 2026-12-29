# -*- coding: utf-8 -*-
"""钣金高级：折弯表（K 因子/内 R/角度/BA/BD）、展开长度、折弯干涉与孔距检查、CSV 导出。"""
from __future__ import annotations

import csv
import io
import math

MATERIAL_K = {"spcc": 0.40, "sgcc": 0.42, "secc": 0.40, "al5052": 0.38, "al6061": 0.38, "sus304": 0.45,
              "sus301": 0.42, "brass": 0.40, "copper": 0.38, "default": 0.40}
MATERIAL_MIN_R = {"spcc": 0.5, "sgcc": 0.5, "secc": 0.5, "al5052": 1.0, "al6061": 1.5, "sus304": 1.0,
                  "sus301": 1.0, "default": 0.8}


def default_table(thickness: float = 1.5, material: str = "spcc", bend_r: float | None = None) -> dict:
    mat = (material or "spcc").lower()
    t = max(0.3, float(thickness or 1.5))
    r = float(bend_r) if bend_r else round(max(t, t * MATERIAL_MIN_R.get(mat, 0.8)), 2)
    return {
        "material": mat,
        "thickness": t,
        "k_factor": MATERIAL_K.get(mat, 0.4),
        "bend_r": r,
        "min_bend_r": round(2 * t, 2),
        "bends": [],
        "holes": [],
    }


def compute(table: dict) -> dict:
    """计算每条折弯的 BA/BD 与总展开长度。角度为度，长度 mm。"""
    t = float(table.get("thickness", 1.5) or 1.5)
    k0 = float(table.get("k_factor", 0.4) or 0.4)
    r0 = float(table.get("bend_r", t) or t)
    mat = str(table.get("material") or "spcc").lower()
    bends = []
    total_ba = 0.0
    total_outer = 0.0
    total_flat = 0.0
    warnings = []
    for i, b in enumerate(table.get("bends") or []):
        ang = float(b.get("angle", 90) or 0)
        r = float(b.get("r", r0) or r0)
        k = float(b.get("k", k0))
        la = float(b.get("flange_a", 0) or 0)
        lb = float(b.get("flange_b", 0) or 0)
        a = abs(ang)
        ba = math.radians(a) * (r + k * t)
        bd = (2 * (r + t) * math.tan(math.radians(a) / 2.0) - ba) if 0 < a < 180 else 0.0
        outer = la + lb
        flat = outer - bd if (la or lb) else 0.0
        name = b.get("name") or ("折弯%d" % (i + 1))
        if r < 0.8 * t:
            warnings.append("%s：内 R %.2f 小于 0.8×板厚 %.2f，易开裂" % (name, r, t))
        if a <= 0 or a >= 180:
            warnings.append("%s：折弯角度 %.1f° 不合理" % (name, a))
        if la and la < r + 2 * t:
            warnings.append("%s：法兰 A %.1f 小于最小法兰长 R+2t=%.1f" % (name, la, r + 2 * t))
        if lb and lb < r + 2 * t:
            warnings.append("%s：法兰 B %.1f 小于最小法兰长 R+2t=%.1f" % (name, lb, r + 2 * t))
        bends.append({"index": i + 1, "name": name, "angle": round(a, 2), "r": round(r, 3), "k": round(k, 3),
                      "flange_a": round(la, 2), "flange_b": round(lb, 2), "ba": round(ba, 3), "bd": round(bd, 3),
                      "flat_len": round(flat, 3), "outer_len": round(outer, 2)})
        total_ba += ba
        total_outer += outer
        total_flat += flat
    # 折弯间距干涉：以折弯线位置近似，间距 < r + 2t 警告
    positions = []
    for i, b in enumerate(table.get("bends") or []):
        if b.get("pos") is not None:
            positions.append((i + 1, float(b.get("pos") or 0), float(b.get("r", r0) or r0)))
    positions.sort(key=lambda x: x[1])
    for a, b in zip(positions, positions[1:]):
        gap = b[1] - a[1]
        need = max(a[2], b[2]) + 2 * t
        if gap < need:
            warnings.append("折弯%d 与 折弯%d 间距 %.2f 小于 %.2f，可能干涉" % (a[0], b[0], gap, need))
    # 孔到折弯距离检查
    holes = []
    for h in table.get("holes") or []:
        hd = float(h.get("d", 0) or 0)
        dist_bend = h.get("to_bend")
        edge = (float(dist_bend) - hd / 2.0) if dist_bend not in (None, "") else None
        min_edge = 2.5 * t + r0
        ok = True if edge is None else edge >= min_edge - 1e-6
        if not ok:
            warnings.append("孔 %s：孔边距折弯 %.2f 小于 %.2f（R+2.5t），建议加长或加止裂槽" % (
                h.get("name") or "?", edge, min_edge))
        holes.append({"name": h.get("name") or "", "d": hd, "dist_bend": h.get("to_bend"),
                      "edge_dist": None if edge is None else round(edge, 2), "min_edge": round(min_edge, 2), "ok": ok})
    # 展开长度：外尺寸链总和 - 总 BD
    flat_chain = total_outer - sum(b["bd"] for b in bends) if bends else float(table.get("blank_len", 0) or 0)
    min_r_rule = MATERIAL_MIN_R.get(mat, 0.8) * t
    if r0 < min_r_rule - 1e-6:
        warnings.append("默认内 R %.2f 小于材料 %s 推荐最小值 %.2f" % (r0, mat.upper(), min_r_rule))
    return {"ok": True, "material": mat, "thickness": t, "k_factor": k0, "bend_r": r0,
            "bends": bends, "holes": holes, "total_ba": round(total_ba, 3), "total_bd": round(sum(b["bd"] for b in bends), 3),
            "flat_length_chain": round(flat_chain, 3), "flat_length_sum": round(total_flat, 3),
            "warnings": warnings, "min_bend_r": round(min_r_rule, 2),
            "formula": {"BA": "θ(rad) × (R + K×T)", "BD": "2×(R+T)×tan(θ/2) − BA", "flat": "外尺寸A + 外尺寸B − BD"}}


def to_csv(table: dict) -> str:
    res = compute(table)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["折弯序号", "名称", "角度(°)", "内R(mm)", "K因子", "法兰A(mm)", "法兰B(mm)", "BA(mm)", "BD(mm)", "展开长(mm)"])
    for b in res["bends"]:
        w.writerow([b["index"], b["name"], b["angle"], b["r"], b["k"], b["flange_a"], b["flange_b"], b["ba"], b["bd"], b["flat_len"]])
    w.writerow([])
    w.writerow(["材料", res["material"].upper()])
    w.writerow(["板厚 T(mm)", res["thickness"]])
    w.writerow(["默认K因子", res["k_factor"]])
    w.writerow(["默认内R(mm)", res["bend_r"]])
    w.writerow(["总BA(mm)", res["total_ba"]])
    w.writerow(["总BD(mm)", res["total_bd"]])
    w.writerow(["展开长度(mm)", res["flat_length_chain"]])
    for msg in res["warnings"]:
        w.writerow(["警告", msg])
    return "\ufeff" + buf.getvalue()


def table_from_params(code: str, params_schema: list | None = None) -> dict:
    """从脚本顶层常量推断板厚/内 R（如 T、THICK、THICKNESS、BEND_R）。"""
    import re
    t = 1.5
    r = None
    src = code or ""
    m = re.search(r"^\s*(T|THICK|THICKNESS|t)\s*=\s*([0-9.]+)", src, re.M)
    if m:
        try:
            t = float(m.group(2))
        except ValueError:
            pass
    m = re.search(r"^\s*(BEND_R|BEND_RADIUS|bend_r|R)\s*=\s*([0-9.]+)", src, re.M)
    if m:
        try:
            r = float(m.group(2))
        except ValueError:
            pass
    for p in params_schema or []:
        nm = str(p.get("name") or "").upper()
        if nm in ("T", "THICK", "THICKNESS") and p.get("value"):
            try:
                t = float(p["value"])
            except (TypeError, ValueError):
                pass
        if nm in ("BEND_R", "BEND_RADIUS", "R") and p.get("value"):
            try:
                r = float(p["value"])
            except (TypeError, ValueError):
                pass
    tbl = default_table(t, "spcc", r)
    # 若项目参数里能推断出典型折弯数，给 4 折弯盒体默认值
    l = w = h = None
    for p in params_schema or []:
        nm = str(p.get("name") or "").upper()
        try:
            v = float(p.get("value"))
        except (TypeError, ValueError):
            continue
        if nm in ("L", "LENGTH", "W_BOX", "BOX_L"):
            l = v
        elif nm in ("W", "WIDTH", "D", "DEPTH"):
            w = v
        elif nm in ("H", "HEIGHT", "HH"):
            h = v
    if l and w and h:
        rr = tbl["bend_r"]
        tbl["bends"] = [
            {"name": "折弯1", "angle": 90, "flange_a": l, "flange_b": h, "r": rr, "k": tbl["k_factor"]},
            {"name": "折弯2", "angle": 90, "flange_a": l, "flange_b": h, "r": rr, "k": tbl["k_factor"]},
            {"name": "折弯3", "angle": 90, "flange_a": w, "flange_b": h, "r": rr, "k": tbl["k_factor"]},
            {"name": "折弯4", "angle": 90, "flange_a": w, "flange_b": h, "r": rr, "k": tbl["k_factor"]},
        ]
    return tbl
