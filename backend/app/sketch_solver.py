# -*- coding: utf-8 -*-
"""2D 约束草图求解器（scipy least_squares）与 build123d 代码生成。

草图 JSON：
{
  "points": [{"id": "p1", "x": 0, "y": 0}, ...],
  "entities": [
    {"id": "e1", "type": "line", "p1": "p1", "p2": "p2"},
    {"id": "c1", "type": "circle", "center": "p3", "r": 10},
    {"id": "a1", "type": "arc", "center": "p4", "p1": "p5", "p2": "p6"}
  ],
  "constraints": [
    {"type": "fix", "p": "p1", "x": 0, "y": 0} | {"type": "fix", "e": "e1"}
    {"type": "horizontal"|"vertical", "e": "e1"},
    {"type": "coincident", "p1": "p1", "p2": "p2"},
    {"type": "parallel"|"perpendicular"|"equal"|"concentric"|"tangent", "e1": "...", "e2": "..."},
    {"type": "distance", "p1": "...", "p2": "...", "value": 20} | {"type": "distance", "e": "e1", "value": 20},
    {"type": "radius", "e": "c1", "value": 10},
    {"type": "angle", "e1": "e1", "e2": "e2", "value": 45}
  ]
}
"""
from __future__ import annotations

import math

import numpy as np


def _ent_map(sk: dict) -> dict:
    return {e["id"]: e for e in (sk.get("entities") or [])}


def _line_pts(sk: dict, em: dict, eid: str):
    e = em.get(eid)
    if not e or e.get("type") != "line":
        raise ValueError("约束引用的 %s 不是直线" % eid)
    return e["p1"], e["p2"]


def _pt_index(sk: dict) -> dict[str, int]:
    return {p["id"]: i for i, p in enumerate(sk.get("points") or [])}


def _vec_of_entity(sk: dict, em: dict, eid: str):
    e = em[eid]
    t = e.get("type")
    if t == "line":
        return ("line", e["p1"], e["p2"])
    if t == "circle":
        return ("circle", e["center"], None)
    if t == "arc":
        return ("arc", e["center"], e["p1"])
    raise ValueError("未知图元类型 %s" % t)


def solve(sketch: dict, max_nfev: int = 400) -> dict:
    """求解约束，返回更新后的草图与收敛信息。"""
    pts = [dict(p, x=float(p.get("x", 0)), y=float(p.get("y", 0))) for p in (sketch.get("points") or [])]
    ents = [dict(e) for e in (sketch.get("entities") or [])]
    cons = [dict(c) for c in (sketch.get("constraints") or [])]
    sk = {"points": pts, "entities": ents, "constraints": cons}
    pidx = _pt_index(sk)
    em = _ent_map(sk)
    if not pts:
        return {"ok": False, "error": "草图为空", "sketch": sk, "max_residual": 0, "iterations": 0}
    # 变量：所有点 x,y；圆的 r 放在末尾
    n_pv = len(pts) * 2
    circles = [e for e in ents if e.get("type") == "circle"]
    cidx = {c["id"]: i for i, c in enumerate(circles)}
    x0 = np.zeros(n_pv + len(circles))
    for i, p in enumerate(pts):
        x0[2 * i], x0[2 * i + 1] = p["x"], p["y"]
    for i, c in enumerate(circles):
        x0[n_pv + i] = float(c.get("r", 10) or 10)

    def P(x, pid):
        i = pidx.get(pid)
        if i is None:
            raise ValueError("未找到点 %s" % pid)
        return x[2 * i], x[2 * i + 1]

    def C(x, eid):
        e = em[eid]
        cx, cy = P(x, e["center"])
        if e.get("type") == "circle":
            r = x[n_pv + cidx[eid]]
        else:
            r = math.hypot(*P(x, e["p1"]) - np.array([cx, cy]))
        return np.array([cx, cy]), r

    def residuals(x):
        r = []

        def line_dir(eid):
            e = em[eid]
            a = np.array(P(x, e["p1"]))
            b = np.array(P(x, e["p2"]))
            return a, b, b - a

        for c in cons:
            t = (c.get("type") or "").lower()
            try:
                if t == "fix":
                    if "p" in c:
                        px, py = P(x, c["p"])
                        r += [px - float(c.get("x", pts[pidx[c["p"]]]["x"])), py - float(c.get("y", pts[pidx[c["p"]]]["y"]))]
                    elif "e" in c:
                        a, b, _ = line_dir(c["e"])
                        a0 = pts[pidx[em[c["e"]]["p1"]]]
                        b0 = pts[pidx[em[c["e"]]["p2"]]]
                        r += [a[0] - a0["x"], a[1] - a0["y"], b[0] - b0["x"], b[1] - b0["y"]]
                elif t == "horizontal":
                    a, b, _ = line_dir(c["e"])
                    r.append(b[1] - a[1])
                elif t == "vertical":
                    a, b, _ = line_dir(c["e"])
                    r.append(b[0] - a[0])
                elif t == "coincident":
                    a = np.array(P(x, c["p1"]))
                    b = np.array(P(x, c["p2"]))
                    r += [a[0] - b[0], a[1] - b[1]]
                elif t in ("parallel", "perpendicular"):
                    _, _, d1 = line_dir(c["e1"])
                    _, _, d2 = line_dir(c["e2"])
                    n1 = np.linalg.norm(d1) + 1e-12
                    n2 = np.linalg.norm(d2) + 1e-12
                    if t == "parallel":
                        r.append((d1[0] * d2[1] - d1[1] * d2[0]) / (n1 * n2) * 20.0)
                    else:
                        r.append((d1[0] * d2[0] + d1[1] * d2[1]) / (n1 * n2) * 20.0)
                elif t == "equal":
                    k1, _, _ = _vec_of_entity(sk, em, c["e1"])
                    k2, _, _ = _vec_of_entity(sk, em, c["e2"])
                    if k1 == "line" and k2 == "line":
                        _, _, d1 = line_dir(c["e1"])
                        _, _, d2 = line_dir(c["e2"])
                        r.append(np.linalg.norm(d1) - np.linalg.norm(d2))
                    else:
                        _, r1 = C(x, c["e1"])
                        _, r2 = C(x, c["e2"])
                        r.append(r1 - r2)
                elif t == "concentric":
                    c1, _ = C(x, c["e1"])
                    c2, _ = C(x, c["e2"])
                    r += [c1[0] - c2[0], c1[1] - c2[1]]
                elif t == "tangent":
                    k1 = em[c["e1"]].get("type")
                    k2 = em[c["e2"]].get("type")
                    if "line" in (k1, k2):
                        le, ce = (c["e1"], c["e2"]) if k1 == "line" else (c["e2"], c["e1"])
                        a, b, d = line_dir(le)
                        cc, rr = C(x, ce)
                        L = np.linalg.norm(d) + 1e-12
                        dist = abs(d[0] * (cc[1] - a[1]) - d[1] * (cc[0] - a[0])) / L
                        r.append(dist - rr)
                    else:
                        c1, r1 = C(x, c["e1"])
                        c2, r2 = C(x, c["e2"])
                        dd = np.linalg.norm(c1 - c2)
                        # 自动判断外切/内切：取离初值更近者
                        r.append(min(abs(dd - (r1 + r2)), abs(dd - abs(r1 - r2))))
                elif t == "distance":
                    val = float(c.get("value", 0))
                    if "p1" in c and "p2" in c:
                        a = np.array(P(x, c["p1"]))
                        b = np.array(P(x, c["p2"]))
                        r.append(np.linalg.norm(b - a) - val)
                    elif "e" in c:
                        _, _, d = line_dir(c["e"])
                        r.append(np.linalg.norm(d) - val)
                    elif "p" in c and "e" in c:
                        pass
                elif t == "radius":
                    _, rr = C(x, c["e"])
                    r.append(rr - float(c.get("value", 0)))
                elif t == "angle":
                    _, _, d1 = line_dir(c["e1"])
                    _, _, d2 = line_dir(c["e2"])
                    a1 = math.atan2(d1[1], d1[0])
                    a2 = math.atan2(d2[1], d2[0])
                    diff = (a2 - a1) % math.pi
                    target = math.radians(float(c.get("value", 0))) % math.pi
                    r.append((diff - target) * 10.0)
                elif t == "arc_equal_radius":
                    pass
            except Exception:  # noqa: BLE001
                r.append(0.0)
        # 圆弧两端到圆心等距（保持弧有效）
        for e in ents:
            if e.get("type") == "arc":
                cxy = np.array(P(x, e["center"]))
                a = np.array(P(x, e["p1"]))
                b = np.array(P(x, e["p2"]))
                r.append(np.linalg.norm(a - cxy) - np.linalg.norm(b - cxy))
        return np.array(r, dtype=float)

    # 固定点不参与求解？不——用残差约束即可，但为了避免无约束变量漂移给极小正则
    n_vars = len(x0)
    reg = 1e-4

    def fun(x):
        res = residuals(x)
        # 轻微正则：让欠约束自由度倾向于保持初始位置
        return np.concatenate([res, reg * (x - x0)])

    try:
        from scipy.optimize import least_squares
        sol = least_squares(fun, x0, method="trf", max_nfev=max_nfev, xtol=1e-10, ftol=1e-10, gtol=1e-10)
        x = sol.x
        iters = int(sol.nfev)
        ok = bool(sol.success)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": "求解失败：%s" % e, "sketch": sk, "max_residual": 0, "iterations": 0}
    res = residuals(x) if len(cons) or any(e.get("type") == "arc" for e in ents) else np.zeros(0)
    max_res = float(np.max(np.abs(res))) if res.size else 0.0
    for i, p in enumerate(pts):
        p["x"] = round(float(x[2 * i]), 4)
        p["y"] = round(float(x[2 * i + 1]), 4)
    for i, c in enumerate(ents):
        if c.get("type") == "circle":
            c["r"] = round(max(0.01, float(x[n_pv + cidx[c["id"]]])), 4)
    # 自由度估算：变量数 - 独立方程数（近似）
    n_eq = len(res)
    dof = max(0, len(pts) * 2 - n_eq)
    converged = max_res < 1e-2
    return {"ok": converged and ok, "sketch": sk, "max_residual": round(max_res, 6), "iterations": iters,
            "dof": dof, "error": None if converged and ok else ("约束冲突或过约束，最大残差 %.3f" % max_res)}


def _fmt(v: float) -> str:
    f = float(v)
    if abs(f - round(f)) < 1e-6:
        return "%d" % int(round(f))
    return ("%.4f" % f).rstrip("0").rstrip(".")


def _arc_mid(cx, cy, ax, ay, bx, by):
    r = math.hypot(ax - cx, ay - cy)
    a1 = math.atan2(ay - cy, ax - cx)
    a2 = math.atan2(by - cy, bx - cx)
    # 取逆时针短弧的中点
    d = (a2 - a1) % (2 * math.pi)
    if d <= 0:
        d += 2 * math.pi
    am = a1 + d / 2.0
    return cx + r * math.cos(am), cy + r * math.sin(am), r


def sketch_to_code(sketch: dict, feature: str = "extrude", params: dict | None = None) -> str:
    """把求解后的草图生成 build123d 代码（含参数常量）。"""
    params = params or {}
    pts = {p["id"]: (float(p["x"]), float(p["y"])) for p in sketch.get("points") or []}
    ents = sketch.get("entities") or []
    lines = ["from build123d import *", ""]
    if feature == "revolve":
        lines.append("ANGLE = %s  # 旋转角度(度)" % _fmt(float(params.get("angle", 360) or 360)))
    elif feature == "sweep":
        lines.append("PATH_LEN = %s  # 扫掠路径长度" % _fmt(float(params.get("path_len", 50) or 50)))
    else:
        lines.append("HEIGHT = %s  # 拉伸高度" % _fmt(float(params.get("height", 10) or 10)))
    if feature == "extrude" and params.get("taper"):
        lines.append("TAPER = %s  # 拔模斜度(度)" % _fmt(float(params.get("taper", 0))))
    has_profile = any(e.get("type") in ("line", "arc") for e in ents)
    lines += ["", "with BuildSketch() as _sk:"]
    prof_lines: list[str] = []
    circles = []
    for e in ents:
        t = e.get("type")
        try:
            if t == "line":
                x1, y1 = pts[e["p1"]]
                x2, y2 = pts[e["p2"]]
                if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
                    continue
                prof_lines.append("        Line((%s, %s), (%s, %s))" % (_fmt(x1), _fmt(y1), _fmt(x2), _fmt(y2)))
            elif t == "circle":
                cx, cy = pts[e["center"]]
                circles.append((cx, cy, float(e.get("r", 10)), e.get("mode")))
            elif t == "arc":
                cx, cy = pts[e["center"]]
                ax, ay = pts[e["p1"]]
                bx, by = pts[e["p2"]]
                mx, my, _ = _arc_mid(cx, cy, ax, ay, bx, by)
                prof_lines.append("        ThreePointArc((%s, %s), (%s, %s), (%s, %s))" % (
                    _fmt(ax), _fmt(ay), _fmt(mx), _fmt(my), _fmt(bx), _fmt(by)))
        except KeyError:
            continue
    if prof_lines:
        # 显式把 BuildLine 生成的线框交给 make_face（在执行追踪器下更稳健）
        lines.append("    with BuildLine() as _bl:")
        lines += prof_lines
        lines.append("    make_face(_bl.line.edges())")
    for item in circles:
        cx, cy, r = item[0], item[1], item[2]
        mode = item[3] if len(item) > 3 else None
        if mode is None:
            mode = "subtract" if has_profile else "add"
        lines.append("    with Locations((%s, %s)):" % (_fmt(cx), _fmt(cy)))
        if mode == "subtract":
            lines.append("        Circle(%s, mode=Mode.SUBTRACT)" % _fmt(max(0.01, r)))
        else:
            lines.append("        Circle(%s)" % _fmt(max(0.01, r)))
    lines.append("")
    if feature == "extrude":
        if params.get("taper"):
            lines.append("result = extrude(_sk.sketch, amount=HEIGHT, taper=TAPER)")
        elif params.get("symmetric"):
            lines.append("result = extrude(_sk.sketch, amount=HEIGHT / 2, both=True)")
        else:
            lines.append("result = extrude(_sk.sketch, amount=HEIGHT)")
    elif feature == "revolve":
        axis = "Axis.X" if str(params.get("axis", "X")).upper() == "X" else "Axis.Y"
        lines.append("result = revolve(_sk.sketch, %s, ANGLE)" % axis)
    elif feature == "sweep":
        kind = str(params.get("path", "line") or "line")
        if kind == "line":
            lines.append("_path = Line((0, 0, 0), (0, 0, PATH_LEN))")
        elif kind == "helix":
            pitch = float(params.get("pitch", 5) or 5)
            lines.append("_path = Helix(%s, %s, PATH_LEN)" % (_fmt(pitch), _fmt(float(params.get("diameter", 20) or 20))))
        else:
            rad = float(params.get("radius", 30) or 30)
            lines.append("_path = Circle(%s)" % _fmt(rad))
        lines.append("result = sweep(_sk.sketch, path=_path)")
    else:
        lines.append("result = extrude(_sk.sketch, amount=HEIGHT)")
    lines.append("")
    return "\n".join(lines) + "\n"


def default_sketch() -> dict:
    """示例：带一个圆孔的 60×40 板。"""
    return {
        "points": [{"id": "p1", "x": 0, "y": 0}, {"id": "p2", "x": 60, "y": 0},
                   {"id": "p3", "x": 60, "y": 40}, {"id": "p4", "x": 0, "y": 40},
                   {"id": "pc", "x": 30, "y": 20}],
        "entities": [
            {"id": "e1", "type": "line", "p1": "p1", "p2": "p2"},
            {"id": "e2", "type": "line", "p1": "p2", "p2": "p3"},
            {"id": "e3", "type": "line", "p1": "p3", "p2": "p4"},
            {"id": "e4", "type": "line", "p1": "p4", "p2": "p1"},
            {"id": "c1", "type": "circle", "center": "pc", "r": 8},
        ],
        "constraints": [
            {"type": "fix", "p": "p1", "x": 0, "y": 0},
            {"type": "horizontal", "e": "e1"},
            {"type": "vertical", "e": "e2"},
            {"type": "horizontal", "e": "e3"},
            {"type": "vertical", "e": "e4"},
            {"type": "distance", "e": "e1", "value": 60},
            {"type": "distance", "e": "e2", "value": 40},
            {"type": "radius", "e": "c1", "value": 8},
            {"type": "distance", "p1": "p1", "p2": "pc", "value": 36},
            {"type": "distance", "p1": "pc", "p2": "p2", "value": 31},
        ],
    }
