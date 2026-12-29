# -*- coding: utf-8 -*-
"""注塑 / 压铸 DFM 分析：拔模方向搜索、倒扣检测、拔模不足、壁厚与过厚区域、螺丝柱/加强筋校核。

纯 numpy 实现，输入为 STL 三角网格 (N,3,3)。"""
from __future__ import annotations

import math

import numpy as np

from . import mesh_adv


def _norm(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def candidate_directions() -> list[np.ndarray]:
    """26 个候选拔模方向：6 坐标轴 + 8 体对角 + 12 棱对角。"""
    out = []
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                if x == 0 and y == 0 and z == 0:
                    continue
                out.append(_norm((x, y, z)))
    # 排序：先坐标轴，再对角
    out.sort(key=lambda d: (sum(1 for c in d if abs(c) > 1e-9), -abs(d[2])))
    return out


def _face_data(tris: np.ndarray):
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    area = ln / 2.0
    nrm = cr / np.maximum(ln[:, None], 1e-12)
    cen = tris.mean(axis=1)
    return nrm, area, cen


def _occluded_mask(origins: np.ndarray, d: np.ndarray, tris: np.ndarray, eps: float) -> np.ndarray:
    """批量：从 origins 沿 d 发射射线，是否在离开模型前命中其它三角面。"""
    m = len(origins)
    out = np.zeros(m, dtype=bool)
    if m == 0 or len(tris) == 0:
        return out
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    block = max(1, int(1_200_000 // max(1, len(tris))))
    for s in range(0, m, block):
        o = origins[s:s + block]
        tv = o[:, None, :] - v0[None, :, :]                 # (B,N,3)
        pv = np.cross(d[None, :], e2)                       # (N,3)
        det = np.einsum("nj,nj->n", e1, pv)                 # (N,)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)     # (N,)
        u = np.einsum("bnj,nj->bn", tv, pv) * inv[None, :]
        qv = np.cross(tv, e1[None, :, :])                   # (B,N,3)
        v = np.einsum("bnj,j->bn", qv, d) * inv[None, :]
        t = np.einsum("bnj,nj->bn", qv, e2) * inv[None, :]
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > eps) & (t < 1e6)
        out[s:s + block] = hit.any(axis=1)
    return out


def _score_direction(nrm: np.ndarray, area: np.ndarray, cen: np.ndarray, tris: np.ndarray, d: np.ndarray,
                     draft_min: float, eps: float) -> dict:
    nd = nrm @ d
    draft = np.degrees(np.arcsin(np.clip(np.abs(nd), 0.0, 1.0)))
    # 倒扣：朝 +d 的面沿 +d 被遮挡 / 朝 -d 的面沿 -d 被遮挡
    up = nd >= 0
    # 沿 +d：起点向 +d 偏移 eps，避免自交
    occ_p = _occluded_mask(cen + d * eps, d, tris, eps)
    occ_m = _occluded_mask(cen - d * eps, -d, tris, eps)
    under = np.where(up, occ_p, occ_m)
    # 朝 ±d 的顶/底面（|nd| 接近 1）不算欠拔模
    draft_bad = (draft < draft_min) & (~under)
    total = float(area.sum()) or 1.0
    ua = float(area[under].sum())
    da = float(area[draft_bad].sum())
    penalty = (ua * 3.0 + da * 1.5) / total
    score = max(0.0, min(100.0, 100.0 * (1.0 - penalty)))
    return {"direction": [round(float(x), 4) for x in d], "score": round(score, 1),
            "undercut_area": round(ua, 1), "undercut_ratio": round(ua / total, 4),
            "draft_area": round(da, 1), "draft_ratio": round(da / total, 4),
            "undercut_faces": int(under.sum()), "draft_faces": int(draft_bad.sum()),
            "_under": under, "_draft": draft_bad, "_draft_deg": draft, "_nd": nd}


def _pick_sample(area: np.ndarray, limit: int) -> np.ndarray:
    if len(area) <= limit:
        return np.arange(len(area))
    return np.sort(np.argsort(-area)[:limit])


def _per_face_thickness(nrm: np.ndarray, area: np.ndarray, cen: np.ndarray, tris: np.ndarray, idx: np.ndarray,
                        max_samples: int = 220) -> dict:
    """对抽样面沿 -法线 发射射线，返回逐面厚度列表与统计。"""
    idx = idx[:max_samples]
    rows = []
    for i in idx:
        d = -nrm[i]
        c = cen[i]
        t = mesh_adv._ray_tri_hits(c + d * 1e-3, d, tris)
        if np.isfinite(t) and t < 1e4:
            rows.append((int(i), float(t + 1e-3)))
    if not rows:
        return {"ok": False, "faces": []}
    vals = np.array([r[1] for r in rows])
    return {"ok": True, "faces": rows, "min": round(float(vals.min()), 2), "p10": round(float(np.percentile(vals, 10)), 2),
            "median": round(float(np.median(vals)), 2), "max": round(float(vals.max()), 2),
            "mean": round(float(vals.mean()), 2)}


def analyze(tris: np.ndarray, meta: dict | None = None, draft_min: float = 1.0, max_wall: float = 4.0,
            min_wall: float = 0.8, sample_limit: int = 260) -> dict:
    """执行注塑 DFM 分析。draft_min 拔模角下限(°)，max_wall/min_wall 建议壁厚范围(mm)。"""
    if tris is None or len(tris) == 0:
        return {"ok": False, "error": "空网格"}
    draft_min = max(0.0, min(10.0, float(draft_min)))
    max_wall = max(0.5, float(max_wall))
    min_wall = max(0.1, float(min_wall))
    nrm, area, cen = _face_data(tris)
    flat = tris.reshape(-1, 3)
    bmin, bmax = flat.min(axis=0), flat.max(axis=0)
    diag = float(np.linalg.norm(bmax - bmin))
    eps = max(1e-3, diag * 1e-4)
    area = np.maximum(area, 1e-12)
    total_area = float(area.sum())

    sidx = _pick_sample(area, sample_limit)
    t_sub = tris[sidx]
    n_sub, a_sub, c_sub = nrm[sidx], area[sidx], cen[sidx]

    cands = []
    for d in candidate_directions():
        r = _score_direction(n_sub, a_sub, c_sub, t_sub, d, draft_min, eps)
        cands.append(r)
    cands.sort(key=lambda r: (-r["score"], r["undercut_area"], r["draft_area"]))
    best_dir = np.array(cands[0]["direction"], dtype=np.float64)

    # 最优方向下全量面评估（面数过多时取面积最大的一批）
    fidx = _pick_sample(area, 2200)
    f_under = np.zeros(len(tris), dtype=bool)
    f_draft = np.zeros(len(tris), dtype=bool)
    f_deg = np.zeros(len(tris), dtype=np.float64)
    nf, af, cf = nrm[fidx], area[fidx], cen[fidx]
    nd = nf @ best_dir
    occ_p = _occluded_mask(cf + best_dir * eps, best_dir, tris, eps)
    occ_m = _occluded_mask(cf - best_dir * eps, -best_dir, tris, eps)
    under = np.where(nd >= 0, occ_p, occ_m)
    draft = np.degrees(np.arcsin(np.clip(np.abs(nd), 0.0, 1.0)))
    dbad = (draft < draft_min) & (~under)
    f_under[fidx] = under
    f_draft[fidx] = dbad
    f_deg[fidx] = draft
    ua = float(area[f_under].sum())
    da = float(area[f_draft].sum())

    # 壁厚（内置工具 + 逐面抽样）
    wall = mesh_adv.wall_thickness(tris, samples=min(120, max(30, len(tris))))
    thick = _per_face_thickness(nrm, area, cen, tris, sidx, max_samples=160)
    thick_faces = []
    thick_area = 0.0
    thin_area = 0.0
    if thick.get("ok"):
        for fi, th in thick["faces"]:
            if th > max_wall:
                thick_area += float(area[fi])
                if len(thick_faces) < 60:
                    thick_faces.append({"c": [round(float(x), 2) for x in cen[fi]], "thickness": round(th, 2)})
            elif th < min_wall:
                thin_area += float(area[fi])

    # 热力图面（抽样到 ≤ 360 个）
    heat_idx = fidx if len(fidx) <= 360 else fidx[np.linspace(0, len(fidx) - 1, 360).astype(int)]
    faces = []
    for i in heat_idx:
        st = "undercut" if f_under[i] else ("draft" if f_draft[i] else "ok")
        faces.append({"c": [round(float(x), 2) for x in cen[i]],
                      "n": [round(float(x), 3) for x in nrm[i]],
                      "a": round(float(area[i]), 1),
                      "draft": round(float(f_deg[i]), 1), "st": st})

    # 螺丝柱 / 孔校核（来自 meta.cyl）
    cyl = (meta or {}).get("cyl") or []
    bosses, holes = [], []
    for c in cyl:
        if not isinstance(c, dict):
            continue
        try:
            d = float(c.get("d") or 0)
            ln = float(c.get("len") or 0)
        except (TypeError, ValueError):
            continue
        if d <= 0:
            continue
        if c.get("kind") == "hole" and d >= 1.5:
            holes.append({"d": round(d, 2), "axis": c.get("axis"), "c": c.get("c"), "len": round(ln, 2)})
        elif c.get("kind") == "boss" and d >= 2.0:
            # 螺丝柱根部直径 / 高度 比值
            ratio = d / max(ln, 1e-6)
            b = {"d": round(d, 2), "h": round(ln, 2), "axis": c.get("axis"), "c": c.get("c"),
                 "ok": ratio <= 3.0, "tip": ""}
            if ratio > 3.0:
                b["tip"] = "螺丝柱过矮过粗（D/H=%.1f）：根部易缩水，建议 D/H ≤ 3 或根部减胶" % ratio
            bosses.append(b)
    # 螺丝柱壁厚：boss 与同轴 hole 配对
    boss_checks = []
    for b in bosses:
        if b["axis"] not in ("X", "Y", "Z"):
            continue
        k = "XYZ".index(b["axis"])
        for h in holes:
            if h["axis"] != b["axis"]:
                continue
            hc = h.get("c") or [0, 0, 0]
            bc = b.get("c") or [0, 0, 0]
            others = [i for i in range(3) if i != k]
            same_axis = (all(abs(hc[i] - bc[i]) < 0.05 for i in others) and abs(hc[k] - bc[k]) <= b["h"] + 1.0
                         and h["d"] < b["d"])
            if same_axis:
                wall_t = (b["d"] - h["d"]) / 2.0
                if 0 < wall_t < 5:
                    ok = 0.5 <= wall_t <= 1.5
                    boss_checks.append({"boss_d": b["d"], "hole_d": h["d"], "wall": round(wall_t, 2), "ok": ok,
                                        "tip": "" if ok else "螺丝柱壁厚 %.2fmm 建议 0.6–1.2mm，过厚易缩水、过薄易开裂" % wall_t})
                    break

    tips = []
    score = 100.0
    if ua / total_area > 0.001:
        score -= min(40.0, 40.0 * ua / total_area * 4 + 8)
        tips.append("存在倒扣面积 %.0f mm²（占 %.1f%%）：需侧抽芯/斜顶，或修改结构消除倒扣" % (ua, 100.0 * ua / total_area))
    if da / total_area > 0.001:
        score -= min(25.0, 25.0 * da / total_area * 4 + 5)
        tips.append("拔模不足面积 %.0f mm²（占 %.1f%%，拔模角 < %.1f°）：建议加大拔模角（外观面 1–3°，内部 1°+）" % (da, 100.0 * da / total_area, draft_min))
    if thick.get("ok") and thick_area / total_area > 0.02:
        score -= min(15.0, 15.0 * thick_area / total_area * 3)
        tips.append("壁厚超过 %.1f mm 的区域约占 %.1f%%：易缩水/翘曲，建议掏胶或加加强筋" % (max_wall, 100.0 * thick_area / total_area))
    if thick.get("ok") and thick_area <= 0 and (thick.get("median") or 0) > max_wall * 0.95:
        score -= 8
        tips.append("整体壁厚偏厚（中位数 %.2f mm）：注塑件常规 1.5–3.0 mm" % thick["median"])
    for b in bosses:
        if not b["ok"]:
            score -= 4
            tips.append(b["tip"])
    for bc in boss_checks:
        if not bc["ok"]:
            score -= 4
            tips.append(bc["tip"])
    if not tips:
        tips.append("未发现明显成型风险：拔模方向合理，无倒扣，壁厚均匀")
    score = max(0.0, min(100.0, score))

    top = [{k: v for k, v in r.items() if not k.startswith("_")} for r in cands[:6]]
    return {
        "ok": True, "score": round(score, 1),
        "draft_min": draft_min, "max_wall": max_wall, "min_wall": min_wall,
        "best": {
            "direction": [round(float(x), 4) for x in best_dir],
            "score": round(cands[0]["score"], 1) if cands else 0,
            "undercut_area": round(ua, 1), "undercut_ratio": round(ua / total_area, 4),
            "draft_area": round(da, 1), "draft_ratio": round(da / total_area, 4),
            "undercut_faces": int(f_under.sum()), "draft_faces": int(f_draft.sum()),
            "face_total": int(len(fidx)), "area_total": round(total_area, 1),
        },
        "candidates": top,
        "faces": faces,
        "wall": wall,
        "thick": {"max_wall": max_wall, "thick_area": round(thick_area, 1), "thin_area": round(thin_area, 1),
                  "thick_ratio": round(thick_area / max(total_area, 1e-9), 4), "faces": thick_faces,
                  "per_face": {"min": thick.get("min"), "p10": thick.get("p10"), "median": thick.get("median"),
                               "max": thick.get("max"), "mean": thick.get("mean")} if thick.get("ok") else None},
        "bosses": bosses, "boss_checks": boss_checks, "holes": holes[:40],
        "bbox": {"min": [round(float(x), 2) for x in bmin], "max": [round(float(x), 2) for x in bmax]},
        "tips": tips,
    }
