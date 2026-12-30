# -*- coding: utf-8 -*-
"""2D 草图求解器新增约束检查（中点/对称/点在线上/点在圆上/水平竖直距离/直径/点到线距离/固定圆与圆弧）。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
from app.sketch_solver import solve  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok  - " if cond else "  FAIL- ") + msg)
    if not cond:
        FAILS.append(msg)


def P(res, pid):
    p = next(x for x in res["sketch"]["points"] if x["id"] == pid)
    return p["x"], p["y"]


def near(a, b, tol=1e-2):
    return abs(a - b) <= tol


def base(points, entities):
    return {"points": points, "entities": entities, "constraints": []}


def main():
    # 1) 中点
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 10, "y": 4}, {"id": "m", "x": 2, "y": 9}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [{"type": "fix", "e": "l1"}, {"type": "midpoint", "p": "m", "e": "l1"}]
    r = solve(sk)
    mx, my = P(r, "m")
    check(r["ok"] and near(mx, 5) and near(my, 2), "midpoint -> (5,2): %s %s ok=%s" % (mx, my, r["ok"]))

    # 2) 点在线上
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 10, "y": 0}, {"id": "p", "x": 3, "y": 4}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [{"type": "fix", "e": "l1"}, {"type": "point_on_line", "p": "p", "e": "l1"}]
    r = solve(sk)
    px, py = P(r, "p")
    check(r["ok"] and near(py, 0) and near(px, 3, 0.2), "point_on_line -> y=0, x~3: %s %s" % (px, py))

    # 3) 点在圆上 + 半径
    sk = base(
        [{"id": "c", "x": 0, "y": 0}, {"id": "p", "x": 8, "y": 3}],
        [{"id": "c1", "type": "circle", "center": "c", "r": 5}],
    )
    sk["constraints"] = [{"type": "fix", "p": "c", "x": 0, "y": 0}, {"type": "radius", "e": "c1", "value": 10}, {"type": "point_on_circle", "p": "p", "e": "c1"}]
    r = solve(sk)
    px, py = P(r, "p")
    check(r["ok"] and near((px * px + py * py) ** 0.5, 10, 0.02), "point_on_circle radius 10: r=%.3f" % ((px * px + py * py) ** 0.5))

    # 4) 对称
    sk = base(
        [{"id": "a", "x": 0, "y": -5}, {"id": "b", "x": 0, "y": 5}, {"id": "p1", "x": 4, "y": 3}, {"id": "p2", "x": 1, "y": 1}],
        [{"id": "axis", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [{"type": "fix", "e": "axis"}, {"type": "fix", "p": "p1", "x": 4, "y": 3}, {"type": "symmetric", "p1": "p1", "p2": "p2", "e": "axis"}]
    r = solve(sk)
    x2, y2 = P(r, "p2")
    check(r["ok"] and near(x2, -4) and near(y2, 3), "symmetric about x=0 -> (-4,3): %s %s ok=%s" % (x2, y2, r["ok"]))

    # 5) 水平 / 竖直距离（带符号）
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 5, "y": 7}],
        [],
    )
    sk["constraints"] = [{"type": "fix", "p": "a", "x": 0, "y": 0}, {"type": "distance_x", "p1": "a", "p2": "b", "value": 20}]
    r = solve(sk)
    bx, by = P(r, "b")
    check(r["ok"] and near(bx, 20) and near(by, 7, 0.2), "distance_x -> x=20, y~7: %s %s" % (bx, by))
    sk["constraints"] = [{"type": "fix", "p": "a", "x": 0, "y": 0}, {"type": "distance_y", "p1": "a", "p2": "b", "value": -12}]
    r = solve(sk)
    bx, by = P(r, "b")
    check(r["ok"] and near(by, -12) and near(bx, 5, 0.2), "distance_y (negative) -> y=-12, x~5: %s %s" % (bx, by))

    # 6) 直径
    sk = base([{"id": "c", "x": 2, "y": 3}], [{"id": "c1", "type": "circle", "center": "c", "r": 5}])
    sk["constraints"] = [{"type": "fix", "p": "c", "x": 2, "y": 3}, {"type": "diameter", "e": "c1", "value": 30}]
    r = solve(sk)
    c1 = next(e for e in r["sketch"]["entities"] if e["id"] == "c1")
    check(r["ok"] and near(c1["r"], 15), "diameter 30 -> r=15: %s" % c1.get("r"))

    # 7) 点到直线距离
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 10, "y": 0}, {"id": "p", "x": 3, "y": 4}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [{"type": "fix", "e": "l1"}, {"type": "distance", "p": "p", "e": "l1", "value": 7}]
    r = solve(sk)
    px, py = P(r, "p")
    check(r["ok"] and near(abs(py), 7, 0.02) and near(px, 3, 0.2), "point-to-line distance 7: %s %s" % (px, py))

    # 8) 固定圆 / 固定圆弧（整图元锁定）
    sk = base([{"id": "c", "x": 1, "y": 2}, {"id": "p", "x": 10, "y": 2}], [{"id": "c1", "type": "circle", "center": "c", "r": 6}])
    sk["constraints"] = [{"type": "fix", "e": "c1"}, {"type": "point_on_circle", "p": "p", "e": "c1"}]
    r = solve(sk)
    cx, cy = P(r, "c")
    px, _py = P(r, "p")
    c1 = next(e for e in r["sketch"]["entities"] if e["id"] == "c1")
    check(r["ok"] and near(cx, 1) and near(cy, 2) and near(c1["r"], 6) and near(px, 7, 0.05),
          "fix circle locks center+radius, point moves to r=6: c=(%s,%s) r=%s p=(%s,%s)" % (cx, cy, c1.get("r"), px, _py))

    sk = base(
        [{"id": "c", "x": 0, "y": 0}, {"id": "p1", "x": 10, "y": 0}, {"id": "p2", "x": 0, "y": 10}],
        [{"id": "a1", "type": "arc", "center": "c", "p1": "p1", "p2": "p2"}],
    )
    sk["constraints"] = [{"type": "fix", "e": "a1"}, {"type": "point_on_line", "p": "p1", "e": "a1"}]
    r = solve(sk)
    x1, y1 = P(r, "p1")
    check(near(x1, 10) and near(y1, 0), "fix arc locks endpoints: p1=(%s,%s)" % (x1, y1))

    # 9) 旧约束行为不回归：水平 + 距离 + 平行
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 8, "y": 2}, {"id": "c", "x": 0, "y": 5}, {"id": "d", "x": 9, "y": 8}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}, {"id": "l2", "type": "line", "p1": "c", "p2": "d"}],
    )
    sk["constraints"] = [
        {"type": "fix", "p": "a", "x": 0, "y": 0}, {"type": "horizontal", "e": "l1"},
        {"type": "distance", "e": "l1", "value": 25}, {"type": "parallel", "e1": "l1", "e2": "l2"},
        {"type": "fix", "p": "c", "x": 0, "y": 5}, {"type": "distance", "e": "l2", "value": 12},
    ]
    r = solve(sk)
    bx, by = P(r, "b")
    dx, dy = P(r, "d")
    check(r["ok"] and near(bx, 25, 0.05) and near(by, 0, 0.05) and near(dy, 5, 0.05) and near(dx, 12, 0.05),
          "legacy constraints regression: b=(%s,%s) d=(%s,%s)" % (bx, by, dx, dy))

    # 10) 冲突检测：固定两端距离 10，却要求距离 20 → 报告 distance 约束冲突
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 10, "y": 0}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [
        {"type": "fix", "p": "a", "x": 0, "y": 0}, {"type": "fix", "p": "b", "x": 10, "y": 0},
        {"type": "distance", "e": "l1", "value": 20},
    ]
    r = solve(sk)
    vs = r.get("violations") or []
    check((not r["ok"]) and len(vs) >= 1 and any(v["index"] == 2 and v["type"] == "distance" and v["residual"] > 1 for v in vs),
          "conflict reported: ok=%s violations=%s" % (r["ok"], vs))

    # 11) 无冲突：violations 为空且 ok
    sk = base(
        [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 10, "y": 0}],
        [{"id": "l1", "type": "line", "p1": "a", "p2": "b"}],
    )
    sk["constraints"] = [
        {"type": "fix", "p": "a", "x": 0, "y": 0}, {"type": "horizontal", "e": "l1"},
        {"type": "distance", "e": "l1", "value": 25},
    ]
    r = solve(sk)
    check(r["ok"] and (r.get("violations") or []) == [], "consistent sketch has no violations: %s" % (r.get("violations"),))

    # 12) 空草图也带 violations 字段
    r = solve({"points": [], "entities": [], "constraints": []})
    check("violations" in r and r["violations"] == [], "empty sketch returns violations=[]")

    print("\n=== %s ===" % ("ALL PASSED" if not FAILS else "%d FAILED" % len(FAILS)))
    for f in FAILS:
        print("  -", f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
