# -*- coding: utf-8 -*-
"""一维公差分析：极值法（WC）/ 均方根法（RSS）/ 蒙特卡洛（正态·均匀·三角分布），含良率、PPM、Cp/Cpk 与贡献度。"""
from __future__ import annotations

import math

import numpy as np


def _dim_row(d: dict) -> dict:
    name = str(d.get("name") or "尺寸")
    nominal = float(d.get("nominal", 0) or 0)
    plus = abs(float(d.get("plus", d.get("tol_plus", 0)) or 0))
    minus = abs(float(d.get("minus", d.get("tol_minus", 0)) or 0))
    # 对称化处理：允许 es/ei（上/下偏差，带符号）
    es = d.get("es")
    ei = d.get("ei")
    if es is not None or ei is not None:
        es = float(es if es is not None else 0.0)
        ei = float(ei if ei is not None else 0.0)
        if es < ei:
            es, ei = ei, es
        plus, minus = max(0.0, es), max(0.0, -ei)
    dist = str(d.get("dist") or "normal").lower()
    if dist not in ("normal", "uniform", "triangular"):
        dist = "normal"
    sens = float(d.get("sens", 1.0) if d.get("sens") is not None else 1.0)
    return {"name": name, "nominal": nominal, "plus": plus, "minus": minus, "dist": dist, "sens": sens}


def analyze(stack, samples: int = 20000, seed: int = 20240101) -> dict:
    if isinstance(stack, dict):
        dims_in = stack.get("dims") or []
    else:
        dims_in = stack or []
    if not isinstance(dims_in, list) or not dims_in:
        raise ValueError("尺寸链至少需要一个组成环")
    if len(dims_in) > 60:
        raise ValueError("尺寸环数量过多（最多 60 个）")
    dims = [_dim_row(d) for d in dims_in if isinstance(d, dict)]
    samples = max(2000, min(100000, int(samples or 20000)))

    nominal = 0.0
    wc_min = 0.0
    wc_max = 0.0
    var_rss = 0.0
    for d in dims:
        s = d["sens"]
        d["mean"] = d["nominal"] + s * (d["plus"] - d["minus"]) / 2.0
        d["tol_sym"] = (d["plus"] + d["minus"]) / 2.0
        nominal += s * d["nominal"]
        wc_max += s * (d["nominal"] + d["plus"])
        wc_min += s * (d["nominal"] - d["minus"])
        var_rss += (abs(s) * d["tol_sym"]) ** 2
    rss_tol = math.sqrt(var_rss)
    wc_center = (wc_max + wc_min) / 2.0

    # Monte Carlo
    rng = np.random.default_rng(seed)
    acc = np.zeros(samples, dtype=np.float64)
    comps = []
    for d in dims:
        s = d["sens"]
        half = d["tol_sym"]
        if d["dist"] == "uniform":
            x = rng.uniform(-half, half, samples)
        elif d["dist"] == "triangular":
            x = rng.triangular(-half, 0.0, half, samples)
        else:
            sigma = half / 3.0
            x = np.clip(rng.normal(0.0, sigma, samples), -half * 1.5, half * 1.5)
        contrib = s * x
        acc += contrib
        d["_mc"] = contrib
    mc = acc + nominal
    mean = float(mc.mean())
    std = float(mc.std(ddof=1))
    mc_min = float(mc.min())
    mc_max = float(mc.max())

    tgt = (stack.get("target") if isinstance(stack, dict) else {}) or {}
    has_target = bool(tgt) and (tgt.get("nominal") is not None or tgt.get("plus") is not None or tgt.get("minus") is not None)
    out: dict = {
        "ok": True, "samples": samples, "nominal": round(nominal, 4),
        "wc": {"min": round(wc_min, 4), "max": round(wc_max, 4), "range": round(wc_max - wc_min, 4), "center": round(wc_center, 4)},
        "rss": {"tol": round(rss_tol, 4), "min": round(wc_center - rss_tol, 4), "max": round(wc_center + rss_tol, 4),
                "range": round(2 * rss_tol, 4)},
        "mc": {"mean": round(mean, 4), "std": round(std, 4), "min": round(mc_min, 4), "max": round(mc_max, 4),
               "p_lo": round(float(np.percentile(mc, 0.135)), 4), "p_hi": round(float(np.percentile(mc, 99.865)), 4)},
    }
    # 直方图（20 档）
    hist, edges = np.histogram(mc, bins=20)
    out["mc"]["hist"] = [int(x) for x in hist]
    out["mc"]["hist_min"] = round(float(edges[0]), 4)
    out["mc"]["hist_max"] = round(float(edges[-1]), 4)

    if has_target:
        tn = float(tgt.get("nominal", nominal) if tgt.get("nominal") is not None else nominal)
        tp = abs(float(tgt.get("plus", 0) or 0))
        tm = abs(float(tgt.get("minus", 0) or 0))
        usl, lsl = tn + tp, tn - tm
        inside = (mc >= lsl) & (mc <= usl)
        yld = float(inside.mean())
        out["target"] = {"nominal": tn, "plus": tp, "minus": tm, "usl": round(usl, 4), "lsl": round(lsl, 4)}
        out["yield"] = round(yld, 6)
        out["ppm"] = round((1.0 - yld) * 1e6, 2)
        out["pass"] = bool(yld >= 0.9999)
        # 极值法/ RSS 判定
        out["wc_pass"] = bool(wc_min >= lsl - 1e-9 and wc_max <= usl + 1e-9)
        out["rss_pass"] = bool(wc_center - rss_tol >= lsl - 1e-9 and wc_center + rss_tol <= usl + 1e-9)
        out["cp"] = round((usl - lsl) / (6.0 * std), 3) if std > 1e-12 else None
        out["cpk"] = round(min(usl - mean, mean - lsl) / (3.0 * std), 3) if std > 1e-12 else None
        out["mc_pass"] = out["pass"]
    else:
        out["target"] = None

    # 贡献度
    total_var = float(np.var(acc)) or 1e-12
    rows = []
    wc_range = max(wc_max - wc_min, 1e-12)
    for d in dims:
        c = d.get("_mc")
        v = float(np.var(c)) if c is not None else 0.0
        tol = (d["plus"] + d["minus"]) * abs(d["sens"])
        rows.append({
            "name": d["name"], "nominal": d["nominal"], "plus": d["plus"], "minus": d["minus"],
            "dist": d["dist"], "sens": d["sens"], "tol_total": round(tol, 4),
            "wc_pct": round(tol / wc_range * 100.0, 2),
            "var_pct": round(v / total_var * 100.0, 2),
            "std": round(math.sqrt(v), 4),
        })
    rows.sort(key=lambda r: -r["var_pct"])
    out["contributors"] = rows
    out["dims"] = [{k: v for k, v in d.items() if not k.startswith("_")} for d in dims]
    return out


def summary_text(res: dict) -> str:
    """生成一段可读的结论文字。"""
    lines = ["封闭环公称 %.3f mm；极值法 %.3f ~ %.3f（%.3f）" % (
        res["nominal"], res["wc"]["min"], res["wc"]["max"], res["wc"]["range"])]
    lines.append("RSS ±%.3f mm；蒙特卡洛均值 %.3f，σ=%.3f" % (res["rss"]["tol"], res["mc"]["mean"], res["mc"]["std"]))
    if res.get("target"):
        lines.append("目标 %.3f +%.3f/-%.3f：蒙特卡洛良率 %.4f%%（%s ppm），Cp=%s Cpk=%s" % (
            res["target"]["nominal"], res["target"]["plus"], res["target"]["minus"],
            res["yield"] * 100, res["ppm"], res["cp"], res["cpk"]))
    top = res["contributors"][0] if res["contributors"] else None
    if top:
        lines.append("最大贡献环：%s（方差占比 %.1f%%）" % (top["name"], top["var_pct"]))
    return "\n".join(lines)
