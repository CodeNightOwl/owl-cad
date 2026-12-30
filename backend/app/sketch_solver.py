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
    {"type": "distance", "p1": "...", "p2": "...", "value": 20} | {"type": "distance", "e": "e1", "value": 20}
        | {"type": "distance", "p": "p1", "e": "e1", "value": 5},
    {"type": "radius", "e": "c1", "value": 10} | {"type": "diameter", "e": "c1", "value": 20},
    {"type": "angle", "e1": "e1", "e2": "e2", "value": 45},
    {"type": "midpoint"|"point_on_line", "p": "p1", "e": "e1"},
    {"type": "point_on_circle", "p": "p1", "e": "c1"},
    {"type": "symmetric", "p1": "p1", "p2": "p2", "e": "e1"},
    {"type": "distance_x"|"distance_y", "p1": "p1", "p2": "p2", "value": 20}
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
    # 保留 plane / offset / path_sketch 等扩展字段
    sk = dict(sketch)
    sk.update({"points": pts, "entities": ents, "constraints": cons})
    pidx = _pt_index(sk)
    em = _ent_map(sk)
    if not pts:
        return {"ok": False, "error": "草图为空", "sketch": sk, "max_residual": 0, "iterations": 0, "violations": []}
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

    blocks: list[tuple[int, int, str]] = []

    def residuals(x):
        r = []
        blocks.clear()

        def line_dir(eid):
            e = em[eid]
            a = np.array(P(x, e["p1"]))
            b = np.array(P(x, e["p2"]))
            return a, b, b - a

        for ci, c in enumerate(cons):
            t = (c.get("type") or "").lower()
            r0 = len(r)
            try:
                if t == "fix":
                    if "p" in c:
                        px, py = P(x, c["p"])
                        r += [px - float(c.get("x", pts[pidx[c["p"]]]["x"])), py - float(c.get("y", pts[pidx[c["p"]]]["y"]))]
                    elif "e" in c:
                        ent = em[c["e"]]
                        et = ent.get("type")
                        if et == "line":
                            a, b, _ = line_dir(c["e"])
                            a0 = pts[pidx[ent["p1"]]]
                            b0 = pts[pidx[ent["p2"]]]
                            r += [a[0] - a0["x"], a[1] - a0["y"], b[0] - b0["x"], b[1] - b0["y"]]
                        elif et == "circle":
                            cc, rr = C(x, c["e"])
                            c0 = pts[pidx[ent["center"]]]
                            r += [cc[0] - c0["x"], cc[1] - c0["y"], rr - float(ent.get("r", 10) or 10)]
                        elif et == "arc":
                            cc, _ = C(x, c["e"])
                            c0 = pts[pidx[ent["center"]]]
                            a = np.array(P(x, ent["p1"]))
                            b = np.array(P(x, ent["p2"]))
                            a0 = pts[pidx[ent["p1"]]]
                            b0 = pts[pidx[ent["p2"]]]
                            r += [cc[0] - c0["x"], cc[1] - c0["y"],
                                  a[0] - a0["x"], a[1] - a0["y"], b[0] - b0["x"], b[1] - b0["y"]]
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
                    elif "p" in c and "e" in c:
                        # 点到直线的（垂直）距离
                        a, b, d = line_dir(c["e"])
                        L = np.linalg.norm(d) + 1e-12
                        pv = np.array(P(x, c["p"]))
                        r.append(abs(d[0] * (pv[1] - a[1]) - d[1] * (pv[0] - a[0])) / L - val)
                    elif "e" in c:
                        _, _, d = line_dir(c["e"])
                        r.append(np.linalg.norm(d) - val)
                elif t in ("distance_x", "distance_y"):
                    a = np.array(P(x, c["p1"]))
                    b = np.array(P(x, c["p2"]))
                    k = 0 if t == "distance_x" else 1
                    r.append((b[k] - a[k]) - float(c.get("value", 0)))
                elif t == "midpoint":
                    a, b, _ = line_dir(c["e"])
                    pv = np.array(P(x, c["p"]))
                    mid = (a + b) / 2.0
                    r += [pv[0] - mid[0], pv[1] - mid[1]]
                elif t == "point_on_line":
                    a, b, d = line_dir(c["e"])
                    L = np.linalg.norm(d) + 1e-12
                    pv = np.array(P(x, c["p"]))
                    r.append((d[0] * (pv[1] - a[1]) - d[1] * (pv[0] - a[0])) / L)
                elif t == "point_on_circle":
                    cc, rr = C(x, c["e"])
                    pv = np.array(P(x, c["p"]))
                    r.append(np.linalg.norm(pv - cc) - rr)
                elif t == "symmetric":
                    # 两点关于直线对称：中点在直线上，且连线垂直于直线
                    a, b, d = line_dir(c["e"])
                    L = np.linalg.norm(d) + 1e-12
                    p1 = np.array(P(x, c["p1"]))
                    p2 = np.array(P(x, c["p2"]))
                    mid = (p1 + p2) / 2.0
                    r.append((d[0] * (mid[1] - a[1]) - d[1] * (mid[0] - a[0])) / L)
                    seg = p2 - p1
                    r.append((d[0] * seg[0] + d[1] * seg[1]) / L)
                elif t == "radius":
                    _, rr = C(x, c["e"])
                    r.append(rr - float(c.get("value", 0)))
                elif t == "diameter":
                    _, rr = C(x, c["e"])
                    r.append(rr * 2.0 - float(c.get("value", 0)))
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
            blocks.append((ci, r0, len(r), t))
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
        return {"ok": False, "error": "求解失败：%s" % e, "sketch": sk, "max_residual": 0, "iterations": 0, "violations": []}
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
    # 逐条约束残差：残差最大的约束即冲突来源，供前端高亮
    violations = []
    for ci, a, b, t in blocks:
        if b <= a:
            continue
        vr = float(np.max(np.abs(res[a:b])))
        if vr > 1e-2:
            violations.append({"index": ci, "type": t, "residual": round(vr, 4)})
    violations.sort(key=lambda v: -v["residual"])
    return {"ok": converged and ok, "sketch": sk, "max_residual": round(max_res, 6), "iterations": iters,
            "dof": dof, "violations": violations,
            "error": None if converged and ok else ("约束冲突或过约束，最大残差 %.3f" % max_res)}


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


_PLANE_EXPR = {"XY": "Plane.XY", "XZ": "Plane.XZ", "YZ": "Plane.YZ"}
# 草图局部坐标轴对应的全局回转轴
_PLANE_AXIS = {
    "XY": {"X": "Axis.X", "Y": "Axis.Y"},
    "XZ": {"X": "Axis.X", "Y": "Axis.Z"},
    "YZ": {"X": "Axis.Y", "Y": "Axis.Z"},
}


def _plane_expr(plane: str, offset: float) -> str:
    base = _PLANE_EXPR.get(plane, "Plane.XY")
    if abs(offset) > 1e-9:
        return "%s.offset(%s)" % (base, _fmt(offset))
    return base


def _profile_body(pts: dict, ents: list) -> list[str]:
    """BuildSketch 内部的轮廓语句（BuildLine / Circle）。"""
    prof_lines: list[str] = []
    circles: list[tuple] = []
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
    has_profile = bool(prof_lines)
    if not has_profile and len(circles) > 1:
        # 纯圆草图：按包含关系自动区分外轮廓与内孔（被奇数个更大的圆包含 => 孔）
        depths = []
        for i, (cx, cy, r, _m) in enumerate(circles):
            d = 0
            for j, (ox, oy, orr, _m2) in enumerate(circles):
                if i != j and orr > r + 1e-6 and math.hypot(cx - ox, cy - oy) + r <= orr + 1e-6:
                    d += 1
            depths.append(d)
        circles = [
            (cx, cy, r, mode if mode is not None else ("subtract" if depths[i] % 2 == 1 else "add"))
            for i, (cx, cy, r, mode) in enumerate(circles)
        ]
    out: list[str] = []
    if prof_lines:
        out.append("    with BuildLine() as _bl:")
        out += prof_lines
        out.append("    make_face(_bl.line.edges())")
    for item in circles:
        cx, cy, r = item[0], item[1], item[2]
        mode = item[3]
        if mode is None:
            mode = "subtract" if has_profile else "add"
        out.append("    with Locations((%s, %s)):" % (_fmt(cx), _fmt(cy)))
        if mode == "subtract":
            out.append("        Circle(%s, mode=Mode.SUBTRACT)" % _fmt(max(0.01, r)))
        else:
            out.append("        Circle(%s)" % _fmt(max(0.01, r)))
    return out


def _path_body(path_sketch: dict) -> list[str]:
    """把引导线草图转成 3D 曲线：草图 (x, y) -> 全局 (X, 0, Z)，起点应在原点沿 +Z 出发。"""
    pts = {p["id"]: (float(p["x"]), float(p["y"])) for p in path_sketch.get("points") or []}
    out: list[str] = []
    for e in path_sketch.get("entities") or []:
        t = e.get("type")
        try:
            if t == "line":
                x1, y1 = pts[e["p1"]]
                x2, y2 = pts[e["p2"]]
                if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
                    continue
                out.append("    Line((%s, 0, %s), (%s, 0, %s))" % (_fmt(x1), _fmt(y1), _fmt(x2), _fmt(y2)))
            elif t == "arc":
                cx, cy = pts[e["center"]]
                ax, ay = pts[e["p1"]]
                bx, by = pts[e["p2"]]
                mx, my, _ = _arc_mid(cx, cy, ax, ay, bx, by)
                out.append("    ThreePointArc((%s, 0, %s), (%s, 0, %s), (%s, 0, %s))" % (
                    _fmt(ax), _fmt(ay), _fmt(mx), _fmt(my), _fmt(bx), _fmt(by)))
        except KeyError:
            continue
    return out


def sketch_to_code(sketch: dict, feature: str = "extrude", params: dict | None = None) -> str:
    """把求解后的草图生成 build123d 代码（含参数常量）。

    params.combine: new（新建/替换当前模型）| add | cut | intersect
    后三者生成可追加到已有 result 脚本末尾的特征片段。
    """
    params = params or {}
    feature = feature if feature in ("extrude", "revolve", "sweep", "loft") else "extrude"
    combo = str(params.get("combine") or "new").lower()
    if combo not in ("add", "cut", "intersect"):
        combo = "new"
    standalone = combo == "new"
    plane = str(sketch.get("plane") or params.get("plane") or "XY").upper()
    if plane not in _PLANE_EXPR:
        plane = "XY"
    offset = float(sketch.get("offset", params.get("offset", 0)) or 0)

    pts = {p["id"]: (float(p["x"]), float(p["y"])) for p in sketch.get("points") or []}
    ents = sketch.get("entities") or []
    lines: list[str] = []
    if standalone:
        lines += ["from build123d import *", ""]
        if feature == "revolve":
            lines.append("ANGLE = %s  # 旋转角度(度)" % _fmt(float(params.get("angle", 360) or 360)))
        elif feature == "sweep":
            lines.append("PATH_LEN = %s  # 扫掠路径长度" % _fmt(float(params.get("path_len", 50) or 50)))
        elif feature == "loft":
            pass
        else:
            lines.append("HEIGHT = %s  # 拉伸高度" % _fmt(float(params.get("height", 10) or 10)))
            if params.get("taper"):
                lines.append("TAPER = %s  # 拔模斜度(度)" % _fmt(float(params.get("taper", 0))))
        lines.append("")
    else:
        fz = {"extrude": "拉伸", "revolve": "旋转", "sweep": "扫掠", "loft": "放样/混合"}[feature]
        cz = {"add": "加材料", "cut": "减材料", "intersect": "相交"}[combo]
        lines += ["# ── 草图特征：%s（%s）──" % (fz, cz)]
    target = "result" if standalone else "_feat"
    call = ""
    err_msg = ""
    if feature == "loft":
        # 放样/混合：主草图 + 额外截面（各自在独立平面/偏移上求解并生成轮廓）
        extra = params.get("loft_sections")
        if not isinstance(extra, list) or not extra:
            extra = sketch.get("loft_sections") or []
        if not isinstance(extra, list):
            extra = []
        if not extra:
            raise ValueError("放样失败：至少需要两个截面（主草图 + 至少一个额外截面）")
        all_secs = [(pts, ents, plane, offset)]
        solved_extra = []
        for i, raw in enumerate(extra):
            n = i + 2
            if not isinstance(raw, dict):
                raise ValueError("放样失败：第 %d 个截面数据无效" % n)
            r = solve(raw)
            if not r.get("ok"):
                raise ValueError("放样截面 %d 约束未收敛：%s" % (n, r.get("error") or "约束冲突或过约束"))
            ssk = r["sketch"]
            solved_extra.append(ssk)
            splane = str(ssk.get("plane") or plane).upper()
            if splane not in _PLANE_EXPR:
                splane = plane
            soff = float(ssk.get("offset", offset) or 0)
            spts = {p["id"]: (float(p["x"]), float(p["y"])) for p in ssk.get("points") or []}
            all_secs.append((spts, ssk.get("entities") or [], splane, soff))
        sketch["loft_sections"] = solved_extra
        lines.append("# 放样/混合：依次连接各截面（至少 2 个）")
        names = []
        for idx, (spts, sents, splane, soff) in enumerate(all_secs):
            body = _profile_body(spts, sents)
            if not any(("make_face" in b) or ("Circle(" in b) for b in body):
                raise ValueError("放样失败：第 %d 个截面没有有效轮廓（需要闭合线框或圆）" % (idx + 1))
            var = "_s%d" % idx
            if splane == "XY" and abs(soff) <= 1e-9:
                lines.append("with BuildSketch() as %s:" % var)
            else:
                lines.append("with BuildSketch(%s) as %s:" % (_plane_expr(splane, soff), var))
            lines += body
            names.append("%s.sketch" % var)
        ruled = str(params.get("ruled")).strip().lower() in ("1", "true", "yes", "on")
        call = "loft([%s], ruled=%s)" % (", ".join(names), "True" if ruled else "False")
        err_msg = "放样失败：请确认各截面轮廓闭合、不自相交、带孔截面的孔数一致且按放样顺序排列（如矩形→矩形、圆→圆），避免截面间距过小"
    elif feature == "sweep":
        # 扫掠：截面必须位于引导线起点并垂直于起点切线（与所选草图平面/偏移无关）
        kind = str(params.get("path", "line") or "line").lower()
        plen_val = float(params.get("path_len", 50) or 50)
        plen_expr = "PATH_LEN" if standalone else _fmt(plen_val)
        lines.append("# 扫掠路径（截面自动对齐路径起点与起点切线方向）")
        if kind == "line":
            lines.append("_path = Line((0, 0, 0), (0, 0, %s))" % plen_expr)
        elif kind == "helix":
            pitch = float(params.get("pitch", 5) or 5)
            dia = float(params.get("diameter", 20) or 20)
            lines.append("_path = Helix(%s, %s, radius=%s)" % (_fmt(pitch), plen_expr, _fmt(dia / 2.0)))
        elif kind == "custom":
            psk = params.get("path_sketch") or sketch.get("path_sketch") or {}
            pb = _path_body(psk if isinstance(psk, dict) else {})
            if not pb:
                raise ValueError("扫掠引导线为空：请先在引导线画布中绘制直线或圆弧路径")
            lines.append("with BuildLine() as _pl:")
            lines += pb
            lines.append("_path = _pl.wire()")
        else:
            rad = float(params.get("radius", 30) or 30)
            lines.append("_path = Circle(%s).wire()" % _fmt(rad))
        lines.append("_sec = Plane(origin=_path @ 0, z_dir=_path % 0)")
        lines.append("with BuildSketch(_sec) as _sk:")
        lines += _profile_body(pts, ents)
        lines.append("")
        # 多截面扫掠：额外截面沿路径分布在位置 t（0~1，主截面位于 0），各自垂直于该处切线
        extra = params.get("sweep_sections")
        if not isinstance(extra, list) or not extra:
            extra = sketch.get("sweep_sections") or []
        if not isinstance(extra, list):
            extra = []
        solved_extra = []
        sec_names = ["_sk.sketch"]
        prev_t = 0.0
        for i, raw in enumerate(extra):
            n = i + 2
            if not isinstance(raw, dict):
                raise ValueError("扫掠失败：第 %d 个截面数据无效" % n)
            r = solve(raw)
            if not r.get("ok"):
                raise ValueError("扫掠截面 %d 约束未收敛：%s" % (n, r.get("error") or "约束冲突或过约束"))
            ssk = r["sketch"]
            tv = ssk.get("t", raw.get("t"))
            if tv is None or tv == "":
                t = round((i + 1) / float(len(extra)), 4)
            else:
                try:
                    t = float(tv)
                except (TypeError, ValueError):
                    raise ValueError("扫掠失败：第 %d 个截面的路径位置 t 无效" % n)
            if not math.isfinite(t) or t <= 0.0 or t > 1.0 + 1e-9:
                raise ValueError("扫掠失败：第 %d 个截面的路径位置 t 必须在 0~1 之间（0 为起点主截面，1 为路径终点）" % n)
            t = min(1.0, t)
            if t <= prev_t + 1e-6:
                raise ValueError("扫掠失败：第 %d 个截面的路径位置 t 必须大于前一个截面（范围 0~1，主截面位于 0）" % n)
            prev_t = t
            ssk["t"] = t
            solved_extra.append(ssk)
            spts = {p["id"]: (float(p["x"]), float(p["y"])) for p in ssk.get("points") or []}
            body = _profile_body(spts, ssk.get("entities") or [])
            if not any(("make_face" in b) or ("Circle(" in b) for b in body):
                raise ValueError("扫掠失败：第 %d 个截面没有有效轮廓（需要闭合线框或圆）" % n)
            var = "_s%d" % (i + 1)
            lines.append("with BuildSketch(Plane(origin=_path @ %s, z_dir=_path %% %s)) as %s:" % (_fmt(t), _fmt(t), var))
            lines += body
            lines.append("")
            sec_names.append("%s.sketch" % var)
        if extra:
            sketch["sweep_sections"] = solved_extra
            call = "sweep([%s], path=_path, multisection=True)" % ", ".join(sec_names)
            err_msg = "多截面扫掠失败：请确认各截面轮廓闭合、沿路径位置 t 递增（0<t≤1）且截面不过大导致自相交"
        else:
            sketch.pop("sweep_sections", None)
            call = "sweep(_sk.sketch, path=_path)"
            err_msg = "扫掠失败：请确认引导线从原点沿 +Z 出发且无急转折返，截面已自动对齐引导线起点"
    else:
        if plane == "XY" and abs(offset) <= 1e-9:
            lines.append("with BuildSketch() as _sk:")
        else:
            lines.append("with BuildSketch(%s) as _sk:" % _plane_expr(plane, offset))
        lines += _profile_body(pts, ents)
        lines.append("")
    if feature == "extrude":
        h = float(params.get("height", 10) or 10)
        h_expr = "HEIGHT" if standalone else _fmt(h)
        taper = float(params.get("taper", 0) or 0)
        direction = str(params.get("direction") or ("both" if params.get("symmetric") else "one")).lower()
        if direction == "both":
            call = "extrude(_sk.sketch, amount=(%s) / 2, both=True%s)" % (
                h_expr, (", taper=%s" % _fmt(taper)) if taper else "")
        elif direction == "reverse":
            call = "extrude(_sk.sketch, amount=-(%s)%s)" % (
                h_expr, (", taper=%s" % _fmt(taper)) if taper else "")
        else:
            call = "extrude(_sk.sketch, amount=%s%s)" % (
                h_expr, (", taper=%s" % _fmt(taper)) if taper else "")
        err_msg = "拉伸失败：请确认草图轮廓闭合且不自相交（开放线框可用圆/矩形/槽口等封闭轮廓）"
    elif feature == "revolve":
        ax = str(params.get("axis", "X") or "X").upper()
        axis_expr = _PLANE_AXIS.get(plane, _PLANE_AXIS["XY"]).get(ax, "Axis.X")
        ang_expr = "ANGLE" if standalone else _fmt(float(params.get("angle", 360) or 360))
        call = "revolve(_sk.sketch, %s, %s)" % (axis_expr, ang_expr)
        err_msg = "旋转失败：请确认旋转轴位于草图平面内且轮廓不自相交"
    # sweep 的 call / err_msg 已在上方与路径、截面一起生成
    lines.append("try:")
    lines.append("    %s = %s" % (target, call))
    lines.append("except Exception as _e:")
    lines.append("    raise ValueError(%r) from _e" % err_msg)
    if not standalone:
        op = {"add": "+", "cut": "-", "intersect": "&"}[combo]
        lines.append("result = result %s _feat" % op)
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
