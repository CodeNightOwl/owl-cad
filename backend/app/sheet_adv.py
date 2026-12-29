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


# ═══════════════════════ 钣金成形工艺计算与折弯线展开导出 ═══════════════════════

# 压铆螺母 / 螺柱（PEM 类）推荐安装孔与最小板厚
PEM_TABLE = {
    "M2.5": {"hole": 4.2, "min_t": 0.8, "nut_type": "CLS-M2.5"},
    "M3": {"hole": 4.2, "min_t": 0.8, "nut_type": "CLS-M3"},
    "M4": {"hole": 5.4, "min_t": 1.0, "nut_type": "CLS-M4"},
    "M5": {"hole": 6.4, "min_t": 1.2, "nut_type": "CLS-M5"},
    "M6": {"hole": 8.7, "min_t": 1.5, "nut_type": "CLS-M6"},
    "M8": {"hole": 11.0, "min_t": 2.0, "nut_type": "CLS-M8"},
    "M10": {"hole": 14.0, "min_t": 2.5, "nut_type": "CLS-M10"},
}


def _fmt(v, n=2):
    return ("%." + str(n) + "f") % float(v)


def forming_calc(payload: dict) -> dict:
    """钣金成形校核：百叶窗、冲桥、压铆螺母/螺柱、沉孔、折弯释放槽、包边（压死边）。"""
    from . import gb
    from .gb import CLEARANCE, CSINK
    pl = payload or {}
    t = max(0.3, float(pl.get("thickness", 1.5) or 1.5))
    mat = str(pl.get("material") or "spcc").lower()
    r0 = float(pl.get("bend_r") or round(max(t, t * MATERIAL_MIN_R.get(mat, 0.8)), 2))
    warnings: list[str] = []
    out: dict = {"ok": True, "thickness": round(t, 2), "material": mat, "bend_r": round(r0, 2)}

    # ① 百叶窗 / ② 冲桥：同属冲切+翻边结构，按节距与桥宽校核
    def _slots(items, title):
        rows = []
        for i, it in enumerate(items or []):
            L = float(it.get("length", 20) or 0)
            W = float(it.get("width", 5) or 0)
            n = max(1, int(it.get("count", 1) or 1))
            bridge = float(it.get("bridge", 0) or 0)          # 肋宽：相邻开口间距
            if not bridge:
                bridge = max(2.0 * t, 2.0)
            side_edge = float(it.get("edge", 0) or max(1.5 * t, 2.0))
            pitch = W + bridge
            total = n * W + (n - 1) * bridge
            span = total + 2 * side_edge
            w = []
            if W < 2.0 * t:
                w.append("%s#%d：开口宽 %.1f 小于 2t=%.2f，翻边易撕裂" % (title, i + 1, W, 2 * t))
            if L < 3.0 * W:
                w.append("%s#%d：开口长 %.1f 建议 ≥ 3×宽 = %.2f" % (title, i + 1, L, 3 * W))
            if bridge < 2.0 * t:
                w.append("%s#%d：肋宽 %.1f 小于 2t=%.2f，建议加大间距" % (title, i + 1, bridge, 2 * t))
            if side_edge < 1.5 * t:
                w.append("%s#%d：端部边距 %.1f 小于 1.5t=%.2f，冲切易变形" % (title, i + 1, side_edge, 1.5 * t))
            # 翻边桥高：百叶窗常用 0.6~1.2×W，冲桥 0.5~1.0×W
            h_min, h_max = (0.6 * W, 1.2 * W)
            cut_len = n * (2 * L + 2 * W * 0.5 + 2 * math.pi * 0.5 * W * 0.5) if False else n * (2 * L + 2 * (W + 2 * t))
            rows.append({"index": i + 1, "length": round(L, 2), "width": round(W, 2), "count": n,
                         "bridge": round(bridge, 2), "pitch": round(pitch, 2), "total_len": round(total, 2),
                         "span": round(span, 2), "side_edge": round(side_edge, 2),
                         "height_range": [round(h_min, 2), round(h_max, 2)],
                         "cut_length_est": round(cut_len, 1), "ok": len(w) == 0, "warnings": w})
            warnings.extend(w)
        return rows

    out["louvers"] = _slots(pl.get("louvers"), "百叶窗")
    out["bridges"] = _slots(pl.get("bridges"), "冲桥")

    # ③ 压铆螺母 / 螺柱
    pem_rows = []
    for i, it in enumerate(pl.get("pem") or []):
        th = str(it.get("thread") or "M3").upper()
        kind = "stud" if str(it.get("type") or "nut").lower().startswith("s") else "nut"
        info = PEM_TABLE.get(th)
        w = []
        if info is None:
            w.append("压铆件#%d：不支持的螺纹规格 %s（支持 %s）" % (i + 1, th, "/".join(PEM_TABLE.keys())))
            pem_rows.append({"index": i + 1, "thread": th, "type": kind, "ok": False, "warnings": w})
            warnings.extend(w)
            continue
        hole = float(it.get("hole_d") or info["hole"])
        sheet_t = float(it.get("sheet_t", t) or t)
        min_edge = 2.0 * hole
        min_pitch = 3.0 * hole
        if sheet_t < info["min_t"] - 1e-6:
            w.append("压铆件#%d：板厚 %.2f 小于 %s 推荐最小板厚 %.2f，压铆强度不足（需≥3 牙）"
                     % (i + 1, sheet_t, th, info["min_t"]))
        if abs(hole - info["hole"]) > 0.15:
            w.append("压铆件#%d：安装孔径 %.2f 与推荐值 %.2f 偏差较大" % (i + 1, hole, info["hole"]))
        if it.get("edge") is not None and float(it.get("edge") or 0) < min_edge:
            w.append("压铆件#%d：孔中心到边 %.2f 小于 %.2f（2×孔径）" % (i + 1, float(it.get("edge") or 0), min_edge))
        if it.get("pitch") is not None and float(it.get("pitch") or 0) < min_pitch:
            w.append("压铆件#%d：孔中心距 %.2f 小于 %.2f（3×孔径）" % (i + 1, float(it.get("pitch") or 0), min_pitch))
        pem_rows.append({"index": i + 1, "thread": th, "type": kind, "hole_d": round(hole, 2),
                         "rec_hole_d": info["hole"], "min_t": info["min_t"], "sheet_t": round(sheet_t, 2),
                         "min_edge": round(min_edge, 2), "min_pitch": round(min_pitch, 2),
                         "ok": len(w) == 0, "warnings": w})
        warnings.extend(w)
    out["pem"] = pem_rows

    # ④ 沉头 / 沉孔
    csk_rows = []
    for i, it in enumerate(pl.get("countersinks") or []):
        th = str(it.get("screw") or "M4").upper()
        sheet_t = float(it.get("sheet_t", t) or t)
        kind = str(it.get("kind") or "csink").lower()
        w = []
        if th not in CLEARANCE:
            w.append("沉孔#%d：未知螺钉规格 %s" % (i + 1, th))
            csk_rows.append({"index": i + 1, "screw": th, "ok": False, "warnings": w})
            warnings.extend(w)
            continue
        if kind in ("cbore", "counterbore") and th in gb.CBORE:
            d_cb, depth = gb.CBORE[th]
            remaining = sheet_t - depth
            if remaining < 0.3 * sheet_t:
                w.append("沉孔#%d：%s 沉孔深 %.1f 过大，剩余板厚 %.2f < 0.3t，建议改用薄头螺钉或加厚" % (i + 1, th, depth, max(0.0, remaining)))
            csk_rows.append({"index": i + 1, "screw": th, "kind": "cbore", "hole_d": CLEARANCE[th], "cbore_d": d_cb,
                             "depth": depth, "sheet_t": round(sheet_t, 2), "remaining": round(remaining, 2),
                             "ok": len(w) == 0, "warnings": w})
        else:
            if th in CSINK:
                d_head, depth90 = CSINK[th]
            else:
                d_head, depth90 = CLEARANCE[th] * 1.8, (CLEARANCE[th] * 0.8) / 2.0
            d_csk = float(it.get("head_d") or (d_head + 0.2))
            angle = float(it.get("angle", 90) or 90)
            # 90° 沉头: 沉入深度 = (d_csk - hole)/2 / tan(angle/2)
            hole = CLEARANCE[th]
            need = (d_csk - hole) / 2.0 / math.tan(math.radians(angle / 2.0))
            remaining = sheet_t - need
            if remaining < 0.3 * sheet_t:
                w.append("沉头#%d：%s 沉头 %.1f° 头径 %.1f 需板厚 ≥ %.2f，当前 %.2f（剩余 %.2f < 0.3t），"
                         "建议改用沉头凸台或加大板厚" % (i + 1, th, angle, d_csk, need / 0.7, sheet_t, max(0.0, remaining)))
            csk_rows.append({"index": i + 1, "screw": th, "kind": "csink", "hole_d": hole, "head_d": round(d_csk, 2),
                             "angle": angle, "depth": round(need, 2), "sheet_t": round(sheet_t, 2),
                             "remaining": round(remaining, 2), "min_sheet_t": round(need / 0.7, 2),
                             "ok": len(w) == 0, "warnings": w})
        warnings.extend(w)
    out["countersinks"] = csk_rows

    # ⑤ 折弯释放槽（止裂槽）
    rel_rows = []
    for i, it in enumerate(pl.get("reliefs") or []):
        rt = float(it.get("t", t) or t)
        rr = float(it.get("r", r0) or r0)
        kind = str(it.get("kind") or "round").lower()
        width = rt + 0.2
        depth = rr + 0.5 * rt
        radius = width / 2.0 if kind == "round" else 0.0
        w = []
        if rt < 0.5:
            w.append("释放槽#%d：板厚 %.2f 过小" % (i + 1, rt))
        rel_rows.append({"index": i + 1, "kind": kind, "t": round(rt, 2), "r": round(rr, 2),
                         "width": round(width, 2), "depth": round(depth, 2), "radius": round(radius, 2),
                         "note": "槽宽 ≥ t+0.2、槽深 ≥ R+0.5t（圆头槽半径=槽宽/2）",
                         "ok": len(w) == 0, "warnings": w})
        warnings.extend(w)
    out["reliefs"] = rel_rows

    # ⑥ 包边（压死边 / 180° 折弯）
    hem_rows = []
    for i, it in enumerate(pl.get("hems") or []):
        ht = float(it.get("t", t) or t)
        hr = float(it.get("r", max(0.5 * ht, 0.3)) or max(0.5 * ht, 0.3))
        hl = float(it.get("hem_len", it.get("length", 0)) or 0)
        kind = str(it.get("kind") or "closed").lower()   # closed 压死边 / teardrop 水滴边 / open 开边
        w = []
        if kind == "closed":
            allowance = 0.4 * ht              # 经验展开扣除量（软钢/铝，R≈t/2）
            min_len = 3.5 * ht + hr
            if hl and hl < min_len:
                w.append("包边#%d：包边长度 %.2f 小于最小 %.2f（3.5t+R），压不平" % (i + 1, hl, min_len))
            flat_add = hl - allowance if hl else 0.0
            rows = {"index": i + 1, "kind": kind, "t": round(ht, 2), "r": round(hr, 2), "hem_len": round(hl, 2),
                    "allowance": round(allowance, 3), "min_hem_len": round(min_len, 2),
                    "flat_len": round(flat_add, 3),
                    "note": "压死边展开 = A + B − 0.4t（B 为包边外尺寸，经验值，首件需实测修正）",
                    "ok": len(w) == 0, "warnings": w}
            if hr > 0.6 * ht:
                rows["warnings"].append("包边#%d：内 R %.2f 偏大（建议 ≤ 0.5t=%.2f），压死边会回弹" % (i + 1, hr, 0.5 * ht))
                rows["ok"] = False
        elif kind == "teardrop":
            ba = math.pi * (hr + 0.5 * ht)
            rows = {"index": i + 1, "kind": kind, "t": round(ht, 2), "r": round(hr, 2), "hem_len": round(hl, 2),
                    "allowance": round(0.5 * ht, 3),
                    "flat_len": round(hl - 0.5 * ht, 3) if hl else 0.0,
                    "note": "水滴包边（开边）展开 = A + B − 0.5t（经验值），弧段 BA = π(R + 0.5t)",
                    "arc_ba": round(ba, 3), "ok": len(w) == 0, "warnings": w}
        else:
            short = 0.5 * ht
            if hl and hl < 2.0 * ht + hr:
                w.append("包边#%d：开式包边长度 %.2f 建议 ≥ 2t+R = %.2f" % (i + 1, hl, 2.0 * ht + hr))
            rows = {"index": i + 1, "kind": "open", "t": round(ht, 2), "r": round(hr, 2), "hem_len": round(hl, 2),
                    "allowance": round(short, 3), "flat_len": round(hl - short, 3) if hl else 0.0,
                    "min_hem_len": round(2.0 * ht + hr, 2),
                    "note": "开式包边（微边）展开 ≈ 外尺寸 − 0.5t（经验值）", "ok": len(w) == 0, "warnings": w}
        warnings.extend(rows["warnings"])
        hem_rows.append(rows)
    out["hems"] = hem_rows
    out["warnings"] = warnings
    out["summary"] = {"total": sum(len(out[k]) for k in ("louvers", "bridges", "pem", "countersinks", "reliefs", "hems")),
                      "warnings": len(warnings)}
    return out


def unfold(table: dict) -> dict:
    """按折弯表生成展开示意：毛坯矩形 + 折弯线（位置/方向/角度）。"""
    res = compute(table)
    t = res["thickness"]
    blank_w = float(table.get("blank_w") or table.get("width") or 100.0)
    flat_len = float(res["flat_length_chain"] or 0.0)
    blank_h = float(table.get("blank_h") or (flat_len if flat_len > 0 else 100.0))
    blank_w = max(blank_w, 10.0)
    blank_h = max(blank_h, 10.0)
    raw_bends = table.get("bends") or []
    bends = res["bends"]
    lines = []
    nb = len(bends)
    for i, b in enumerate(bends):
        raw = raw_bends[i] if i < len(raw_bends) else {}
        pos = raw.get("pos")
        if pos in (None, ""):
            pos = blank_h * (i + 1) / float(nb + 1)
        pos = max(0.0, min(blank_h, float(pos)))
        d = str(raw.get("dir") or raw.get("direction") or "up").lower()
        direction = "down" if d.startswith("d") or d in ("下", "下折", "负", "-") else "up"
        ang = b["angle"]
        label = "%s %.0f°" % ("下折" if direction == "down" else "上折", ang)
        lines.append({"name": b["name"], "index": b["index"], "pos": round(pos, 3), "dir": direction,
                      "angle": ang, "r": b["r"], "label": label, "ba": b["ba"]})
    lines.sort(key=lambda x: x["pos"])
    return {"ok": True, "material": res["material"].upper(), "thickness": round(t, 3),
            "blank_w": round(blank_w, 2), "blank_h": round(blank_h, 2), "lines": lines,
            "warnings": res["warnings"],
            "note": "折弯线位置沿展开长度方向（Y 向）定位；FOLD-UP 实线为向上折，FOLD-DOWN 虚线为向下折"}


def unfold_dxf(u: dict) -> str:
    """展开图 DXF：OUTLINE 外轮廓 / FOLD-UP 上折线 / FOLD-DOWN 下折线 / FOLD-TEXT 标注。"""
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.layers.add("OUTLINE", color=7)
    doc.layers.add("FOLD-UP", color=1, linetype="Continuous")
    doc.layers.add("FOLD-DOWN", color=5, linetype="DASHED")
    doc.layers.add("FOLD-TEXT", color=3)
    msp = doc.modelspace()
    w, h = float(u["blank_w"]), float(u["blank_h"])
    msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True, dxfattribs={"layer": "OUTLINE"})
    for ln in u.get("lines") or []:
        y = float(ln["pos"])
        layer = "FOLD-DOWN" if ln["dir"] == "down" else "FOLD-UP"
        msp.add_line((0, y), (w, y), dxfattribs={"layer": layer})
        # 折弯线两端标注方向（箭头三角）
        s = 3.0
        if ln["dir"] == "down":
            tri = [(2, y), (2 + s, y + s * 0.6), (2 + s, y - s * 0.6)]
        else:
            tri = [(2, y), (2 + s, y - s * 0.6), (2 + s, y + s * 0.6)]
        msp.add_lwpolyline(tri, close=True, dxfattribs={"layer": layer})
        msp.add_text("%s  R%.1f  L=%s" % (ln["label"], ln["r"], ln["name"]),
                     dxfattribs={"layer": "FOLD-TEXT", "height": 2.5}).set_placement((w * 0.55, y + 1.2))
    msp.add_text("UNFOLD  %s  T=%.2f  %s x %s mm" % (u.get("material", ""), u["thickness"], _fmt(w), _fmt(h)),
                 dxfattribs={"layer": "FOLD-TEXT", "height": 3.5}).set_placement((0, -8))
    msp.add_text("LEGEND: FOLD-UP (red, solid) = bend up; FOLD-DOWN (blue, dashed) = bend down",
                 dxfattribs={"layer": "FOLD-TEXT", "height": 2.2}).set_placement((0, -13))
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()


def unfold_svg(u: dict, title: str = "钣金展开图") -> str:
    w, h = float(u["blank_w"]), float(u["blank_h"])
    scale = min(820.0 / w, 520.0 / h, 8.0)
    pw, ph = w * scale, h * scale
    W = max(pw + 300.0, 560.0)
    H = ph + 130.0
    ox, oy = 40.0, 70.0
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.0f %.0f">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<text x="24" y="32" font-family="sans-serif" font-size="17" fill="#0f172a">%s · %s · T=%.2f mm · 展开 %.1f × %.1f mm</text>'
           % (title, u.get("material", ""), u["thickness"], w, h)]
    # 毛坯（Y 轴向上显示，SVG 向下 → 翻转）
    out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#f8fafc" stroke="#0f172a" stroke-width="1.6"/>'
               % (ox, oy, pw, ph))
    for ln in u.get("lines") or []:
        y_svg = oy + ph - float(ln["pos"]) * scale
        col = "#2563eb" if ln["dir"] == "down" else "#dc2626"
        dash = ' stroke-dasharray="8 5"' if ln["dir"] == "down" else ""
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="1.6"%s/>'
                   % (ox - 18, y_svg, ox + pw + 18, y_svg, col, dash))
        out.append('<text x="%.2f" y="%.2f" font-family="sans-serif" font-size="12" fill="%s">%s · %s</text>'
                   % (ox + pw + 24, y_svg + 4, col, ln["label"], ln["name"]))
        # 方向箭头
        tri = [(ox - 26, y_svg), (ox - 36, y_svg - 6), (ox - 36, y_svg + 6)] if ln["dir"] == "down" else \
              [(ox - 26, y_svg), (ox - 36, y_svg + 6), (ox - 36, y_svg - 6)]
        out.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % p for p in tri), col))
    # 尺寸线
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#64748b" stroke-width="1"/>' % (ox, oy + ph + 22, ox + pw, oy + ph + 22))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#334155">宽 %.1f</text>'
               % (ox + pw / 2, oy + ph + 38, w))
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#64748b" stroke-width="1"/>' % (ox - 44, oy, ox - 44, oy + ph))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#334155" transform="rotate(-90 %.1f %.1f)">展开长 %.1f</text>'
               % (ox - 52, oy + ph / 2, ox - 52, oy + ph / 2, h))
    # 图例
    ly = 56.0
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#dc2626" stroke-width="2"/><text x="%.1f" y="%.1f" font-family="sans-serif" font-size="12" fill="#334155">上折线（实线）</text>'
               % (W - 180, ly, W - 150, ly, W - 144, ly + 4))
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#2563eb" stroke-width="2" stroke-dasharray="6 4"/><text x="%.1f" y="%.1f" font-family="sans-serif" font-size="12" fill="#334155">下折线（虚线）</text>'
               % (W - 180, ly + 20, W - 150, ly + 20, W - 144, ly + 24))
    if u.get("warnings"):
        out.append('<text x="24" y="%.1f" font-family="sans-serif" font-size="11" fill="#b45309">注意：%s</text>'
                   % (H - 10, "；".join(u["warnings"][:2])[:90]))
    out.append("</svg>")
    return "\n".join(out)
