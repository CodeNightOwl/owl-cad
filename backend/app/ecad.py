# -*- coding: utf-8 -*-
"""EDA 协同：解析 KiCad .kicad_pcb（S 表达式），提取板框 / 封装 / 焊盘 / 安装孔 / 网络，
并提供外壳配合校核（边沿连接器开孔、螺丝柱定位、高度检查）与板框 DXF/SVG 导出。"""
from __future__ import annotations

import io
import math
import re

# 封装名关键字 → 默认器件高度（mm），用于没有 Height 属性时的估算
_HEIGHT_HINTS = [
    ("electrolytic", 11.5), ("cap_radial", 11.5), ("cp_", 6.0), ("usb", 5.0), ("rj45", 13.5), ("hdmi", 6.0),
    ("pinheader", 8.5), ("pin_header", 8.5), ("conn", 8.5), ("jst", 6.0), ("terminal", 10.0), ("relay", 15.0),
    ("sot-223", 1.8), ("to-220", 15.0), ("to-252", 2.5), ("dip", 4.5), ("soic", 1.8), ("tssop", 1.2), ("ssop", 2.0),
    ("qfp", 1.6), ("qfn", 1.0), ("bga", 1.4), ("crystal", 1.0), ("xtal", 3.0), ("led", 1.2), ("fuse", 4.0),
    ("inductor", 3.0), ("lqfp", 1.6), ("sw_", 5.0), ("tact", 3.5), ("buzzer", 9.5), ("battery", 3.0), ("screw", 5.0),
    ("mountinghole", 1.6), ("testpoint", 2.0),
]


def _tokenize(text: str):
    toks = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c in "()":
            toks.append(c)
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            toks.append(("".join(buf), True))
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n()"':
                j += 1
            toks.append((text[i:j], False))
            i = j
    return toks


def _parse(toks):
    stack = [[]]
    for t in toks:
        if t == "(":
            lst = []
            stack[-1].append(lst)
            stack.append(lst)
        elif t == ")":
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].append(t[0])
    return stack[0]


def _kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def _kid(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def _num(v, default=0.0):
    try:
        return float(v)
    except Exception:  # noqa: BLE001
        return default


def _xy(node):
    """从 (key x y) 或 (key (xy x y)) 读取坐标。"""
    if node is None:
        return None
    if len(node) >= 3 and not isinstance(node[1], list):
        return _num(node[1]), _num(node[2])
    xy = _kid(node, "xy")
    if xy is not None and len(xy) >= 3:
        return _num(xy[1]), _num(xy[2])
    return None


def _rot(x, y, deg):
    if not deg:
        return x, y
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def _fp_height(lib: str, value: str, has_tht: bool, props: dict) -> tuple[float, str]:
    for k in ("Height", "height", "Height(mm)", "Component Height"):
        if k in props and _num(props[k], 0) > 0:
            return round(_num(props[k]), 2), "属性"
    s = (lib + " " + value).lower()
    for kw, h in _HEIGHT_HINTS:
        if kw in s:
            return h, "关键字估算"
    return (6.0 if has_tht else 1.6), "默认估算"


def _pad_from_node(pad) -> dict | None:
    if len(pad) < 3:
        return None
    num = str(pad[1])
    ptype = str(pad[2])
    at = _kid(pad, "at")
    if at is None:
        return None
    x = _num(at[1]) if len(at) > 1 else 0.0
    y = _num(at[2]) if len(at) > 2 else 0.0
    r = _num(at[3]) if len(at) > 3 else 0.0
    size = _kid(pad, "size")
    sw = _num(size[1]) if size and len(size) > 1 else 1.0
    sh = _num(size[2]) if size and len(size) > 2 else sw
    drill = _kid(pad, "drill")
    d = 0.0
    if drill:
        nums = [v for v in drill[1:] if not isinstance(v, list)]
        if nums:
            d = _num(nums[0])
        oval = _kid(drill, "oval")
        if oval:
            d = max(d, 0.0)
    net = _kid(pad, "net")
    net_name = ""
    if net:
        vals = [str(v) for v in net[1:] if not isinstance(v, list)]
        net_name = vals[-1] if vals else ""
    return {"num": num, "type": ptype, "x": x, "y": y, "rot": r, "w": sw, "h": sh, "drill": d, "net": net_name}


def parse_kicad_pcb(text: str, heights: dict | None = None) -> dict:
    """解析 .kicad_pcb 文本 → 板框 / 封装 / 焊盘 / 安装孔 / 网络。单位为 mm。"""
    text = (text or "").strip()
    if not text.startswith("("):
        i = text.find("(kicad_pcb")
        if i < 0:
            raise ValueError("不是有效的 KiCad PCB 文件（缺少 kicad_pcb 根节点）")
        text = text[i:]
    toks = _tokenize(text)
    root = _parse(toks)
    top = None
    for c in root:
        if isinstance(c, list) and c and c[0] == "kicad_pcb":
            top = c
            break
    if top is None:
        raise ValueError("不是有效的 KiCad PCB 文件")
    heights = {str(k).upper(): float(v) for k, v in (heights or {}).items()}

    # 板厚
    thickness = 1.6
    gen = _kid(top, "general")
    if gen is not None:
        th = _kid(gen, "thickness")
        if th is not None and len(th) > 1:
            thickness = _num(th[1], 1.6)
    if thickness <= 0:
        thickness = 1.6

    # 板框（Edge.Cuts）
    outline: list[dict] = []
    pts_all: list[tuple[float, float]] = []
    circles: list[dict] = []

    def _layer_of(node) -> str:
        ly = _kid(node, "layer")
        return str(ly[1]) if ly and len(ly) > 1 else ""

    def _add_graphic(g, ox=0.0, oy=0.0, orot=0.0):
        if not isinstance(g, list) or not g:
            return
        kind = g[0]
        if not str(kind).startswith(("gr_", "fp_")):
            return
        if _layer_of(g) != "Edge.Cuts":
            return

        def tr(p):
            x, y = _rot(p[0], p[1], orot)
            return (x + ox, y + oy)

        k = kind[3:]
        if k == "line":
            a, b = _xy(_kid(g, "start")), _xy(_kid(g, "end"))
            if a and b:
                a, b = tr(a), tr(b)
                outline.append({"kind": "line", "a": a, "b": b})
                pts_all.extend([a, b])
        elif k == "rect":
            a, b = _xy(_kid(g, "start")), _xy(_kid(g, "end"))
            if a and b:
                c = [tr((a[0], a[1])), tr((b[0], a[1])), tr((b[0], b[1])), tr((a[0], b[1]))]
                for i in range(4):
                    outline.append({"kind": "line", "a": c[i], "b": c[(i + 1) % 4]})
                pts_all.extend(c)
        elif k == "circle":
            c, e = _xy(_kid(g, "center")), _xy(_kid(g, "end"))
            if c and e:
                cc = tr(c)
                rad = math.hypot(e[0] - c[0], e[1] - c[1])
                circles.append({"kind": "circle", "c": cc, "r": rad})
                outline.append({"kind": "circle", "c": cc, "r": rad})
                pts_all.extend([(cc[0] - rad, cc[1] - rad), (cc[0] + rad, cc[1] + rad)])
        elif k == "arc":
            a, m, b = _xy(_kid(g, "start")), _xy(_kid(g, "mid")), _xy(_kid(g, "end"))
            if a and m and b:
                pts = [tr(a), tr(m), tr(b)]
                outline.append({"kind": "arc", "a": pts[0], "m": pts[1], "b": pts[2]})
                pts_all.extend(pts)
        elif k == "poly":
            pts_n = _kid(g, "pts")
            if pts_n:
                pp = [tr(_xy(x)) for x in _kids(pts_n, "xy")]
                pp = [p for p in pp if p]
                if len(pp) >= 2:
                    outline.append({"kind": "poly", "pts": pp})
                    pts_all.extend(pp)
        elif k in ("curve",):
            pts_n = _kid(g, "pts")
            if pts_n:
                pp = [tr(_xy(x)) for x in _kids(pts_n, "xy")]
                pp = [p for p in pp if p]
                pts_all.extend(pp)

    for g in top:
        if isinstance(g, list):
            _add_graphic(g)

    # 封装
    footprints = []
    nets: dict[str, int] = {}
    for fp in _kids(top, "footprint") + _kids(top, "module"):
        lib = str(fp[1]) if len(fp) > 1 and not isinstance(fp[1], list) else ""
        at = _kid(fp, "at")
        fx = _num(at[1]) if at and len(at) > 1 else 0.0
        fy = _num(at[2]) if at and len(at) > 2 else 0.0
        frot = _num(at[3]) if at and len(at) > 3 else 0.0
        layer = _layer_of(fp) or "F.Cu"
        side = "back" if "B." in layer.upper() else "front"
        props: dict[str, str] = {}
        for pr in _kids(fp, "property"):
            if len(pr) >= 3:
                props[str(pr[1])] = str(pr[2])
        ref = props.get("Reference", "")
        val = props.get("Value", "")
        for ft in _kids(fp, "fp_text"):
            if len(ft) >= 3:
                if ft[1] == "reference" and not ref:
                    ref = str(ft[2])
                elif ft[1] == "value" and not val:
                    val = str(ft[2])
        pads = []
        for pn in _kids(fp, "pad"):
            pd = _pad_from_node(pn)
            if pd is None:
                continue
            ax, ay = _rot(pd["x"], pd["y"], frot)
            pd["x"] = round(ax + fx, 3)
            pd["y"] = round(ay + fy, 3)
            pd["rot"] = round(pd["rot"] + frot, 2)
            pads.append(pd)
            if pd["net"]:
                nets[pd["net"]] = nets.get(pd["net"], 0) + 1
        # 封装内 Edge.Cuts 图形（挖槽/邮票孔）
        for g in fp:
            if isinstance(g, list):
                _add_graphic(g, fx, fy, frot)
        # 器件体范围：焊盘包围盒 + fp_line/fp_rect
        xs: list[float] = []
        ys: list[float] = []
        for pd in pads:
            hw, hh = pd["w"] / 2.0, pd["h"] / 2.0
            for sx, sy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
                rx, ry = _rot(sx, sy, pd["rot"])
                xs.append(pd["x"] + rx)
                ys.append(pd["y"] + ry)
        for g in fp:
            if not isinstance(g, list):
                continue
            if g[0] in ("fp_line", "fp_rect"):
                a, b = _xy(_kid(g, "start")), _xy(_kid(g, "end"))
                if a and b:
                    for px, py in (a, b, (a[0], b[1]), (b[0], a[1])):
                        rx, ry = _rot(px, py, frot)
                        xs.append(rx + fx)
                        ys.append(ry + fy)
        if not xs:
            xs, ys = [fx - 1.0, fx + 1.0], [fy - 1.0, fy + 1.0]
        # 焊盘中心为主体，外伸的丝印不撑大器件体（fp_line 在 courtyard 外时可能偏大，这里取焊盘范围为主）
        pad_xs = [pd["x"] for pd in pads] or [fx]
        pad_ys = [pd["y"] for pd in pads] or [fy]
        n_tht = sum(1 for pd in pads if pd["type"] == "thru_hole")
        n_smd = sum(1 for pd in pads if pd["type"] == "smd")
        n_npth = sum(1 for pd in pads if pd["type"] == "np_thru_hole")
        # 体宽高：焊盘包围盒每边外扩 0.6mm（0603 等贴片本体略大于焊盘），连接器取丝印包围盒
        bw = max(xs) - min(xs) if xs else 2.0
        bh = max(ys) - min(ys) if ys else 2.0
        pad_bw = (max(pad_xs) - min(pad_xs)) if len(pads) > 1 else 0.0
        pad_bh = (max(pad_ys) - min(pad_ys)) if len(pads) > 1 else 0.0
        cx0, cx1 = (min(xs), max(xs)) if max(xs) - min(xs) > pad_bw else (min(pad_xs) - 0.6, max(pad_xs) + 0.6)
        cy0, cy1 = (min(ys), max(ys)) if max(ys) - min(ys) > pad_bh else (min(pad_ys) - 0.6, max(pad_ys) + 0.6)
        key = ref.upper()
        if key in heights:
            hgt, hsrc = heights[key], "用户指定"
        else:
            lib_hints = lib.split(":")[-1]
            hgt, hsrc = _fp_height(lib_hints, val, n_tht > 0, props)
        footprints.append({
            "ref": ref or "?", "value": val, "lib": lib, "x": round(fx, 3), "y": round(fy, 3), "rot": round(frot, 2),
            "side": side, "layer": layer, "w": round(cx1 - cx0, 2), "h": round(cy1 - cy0, 2),
            "rect": [round(cx0, 3), round(cy0, 3), round(cx1, 3), round(cy1, 3)],
            "height": round(hgt, 2), "height_src": hsrc, "pads": len(pads), "smd": n_smd, "tht": n_tht, "npth": n_npth,
            "pad_list": pads,
        })

    if not pts_all:
        # 无 Edge.Cuts：用全部焊盘/器件范围作为板框
        for fp in footprints:
            r = fp["rect"]
            pts_all.extend([(r[0], r[1]), (r[2], r[3])])
    if not pts_all:
        raise ValueError("PCB 文件中没有找到 Edge.Cuts 板框或任何焊盘")
    x0 = min(p[0] for p in pts_all)
    y0 = min(p[1] for p in pts_all)
    x1 = max(p[0] for p in pts_all)
    y1 = max(p[1] for p in pts_all)

    # 安装孔（所有 npth 焊盘 + 名称含 MountingHole 的封装的钻孔）
    holes = []
    for fp in footprints:
        for pd in fp["pad_list"]:
            if pd["type"] == "np_thru_hole" or (pd["drill"] > 0 and pd["type"] != "thru_hole" and not pd["net"]):
                holes.append({"ref": fp["ref"], "x": pd["x"], "y": pd["y"], "d": round(pd["drill"] or min(pd["w"], pd["h"]), 2)})
    # 边距
    for fp in footprints:
        r = fp["rect"]
        fp["edge_dist"] = round(min(r[0] - x0, r[1] - y0, x1 - r[2], y1 - r[3]), 2)

    board = {"min": [round(x0, 3), round(y0, 3)], "max": [round(x1, 3), round(y1, 3)],
             "w": round(x1 - x0, 3), "h": round(y1 - y0, 3), "thickness": round(thickness, 3),
             "area_cm2": round((x1 - x0) * (y1 - y0) / 100.0, 2)}
    net_list = [{"name": k, "pads": v} for k, v in sorted(nets.items(), key=lambda kv: -kv[1])]
    stats = {"footprints": len(footprints), "pads": sum(f["pads"] for f in footprints),
             "smd": sum(f["smd"] for f in footprints), "tht": sum(f["tht"] for f in footprints),
             "npth": len(holes),
             "nets": len(net_list), "holes": len(holes),
             "height_max": round(max([f["height"] for f in footprints] or [0.0]), 2)}
    return {"ok": True, "board": board, "outline": outline, "circles": circles, "footprints": footprints,
            "holes": holes, "nets": net_list, "stats": stats}


def _enclosure_box(enc) -> dict | None:
    if not enc:
        return None
    if isinstance(enc, dict):
        if "w" in enc and "h" in enc:
            depth = enc.get("d", enc.get("depth", enc.get("h")))
            if enc.get("d") is not None or enc.get("depth") is not None:
                return {"w": float(enc["w"]), "h": float(enc["h"]), "d": float(enc.get("d", enc.get("depth")))}
            return {"w": float(enc["w"]), "h": float(enc["h"]), "d": float(enc.get("d", enc.get("depth", 0)) or 0)}
        if "min" in enc and "max" in enc:
            a, b = enc["min"], enc["max"]
            return {"w": float(b[0]) - float(a[0]), "h": float(b[1]) - float(a[1]), "d": float(b[2]) - float(a[2])}
    if isinstance(enc, (list, tuple)) and len(enc) >= 2:
        return {"w": float(enc[0]), "h": float(enc[1]), "d": float(enc[2]) if len(enc) > 2 else 0.0}
    return None


_CONN_RE = re.compile(r"^(J|CN|CON|P|USB|HDMI|RJ|DC|PWR|SW|SJ|X)\d*", re.I)


def analyze_integration(pcb: dict, enclosure=None, clearance: float = 0.5, standoff: float | None = None,
                        wall: float = 2.0) -> dict:
    """PCB 与外壳配合校核：板框间隙、器件高度、边沿连接器开孔、安装孔/螺丝柱定位。"""
    board = pcb["board"]
    bw, bh, bt = board["w"], board["h"], board["thickness"]
    cx = (board["min"][0] + board["max"][0]) / 2.0
    cy = (board["min"][1] + board["max"][1]) / 2.0
    enc = _enclosure_box(enclosure)
    checks: list[dict] = []
    warnings: list[str] = []
    cutouts: list[dict] = []
    standoffs: list[dict] = []

    # ① 板框与外壳间隙
    if enc:
        ew, eh, ed = enc["w"], enc["h"], enc["d"]
        gap_x = (ew - 2 * wall - bw) / 2.0
        gap_y = (eh - 2 * wall - bh) / 2.0
        min_gap = min(gap_x, gap_y)
        if min_gap < 0:
            st, dt = "fail", "板框 %.1f×%.1f 超出外壳内腔 %.1f×%.1f（壁厚 %.1f），装不进去" % (bw, bh, ew - 2 * wall, eh - 2 * wall, wall)
        elif min_gap < clearance - 1e-6:
            st, dt = "warn", "单边间隙 %.2f mm 小于建议值 %.2f mm（板 %.1f×%.1f，内腔 %.1f×%.1f）" % (min_gap, clearance, bw, bh, ew - 2 * wall, eh - 2 * wall)
        else:
            st, dt = "ok", "板框 %.1f×%.1f 放入内腔 %.1f×%.1f，单边间隙 X=%.2f / Y=%.2f mm（≥ %.2f）" % (bw, bh, ew - 2 * wall, eh - 2 * wall, gap_x, gap_y, clearance)
        checks.append({"key": "fit", "name": "板框配合", "status": st, "detail": dt, "values": {"gap_x": round(gap_x, 2), "gap_y": round(gap_y, 2)}})
        if st != "ok":
            warnings.append(dt)
        # 厚度 / 深度
        so = float(standoff if standoff is not None else 0.0)
        hmax = pcb["stats"]["height_max"]
        need_d = so + bt + hmax + 1.0 + wall
        if ed > 0:
            if ed < so + bt + hmax + wall + 0.5:
                dt = "外壳深度 %.1f 不足：螺丝柱 %.1f + 板厚 %.1f + 最高器件 %.1f + 顶壁 %.1f = %.1f mm" % (ed, so, bt, hmax, wall, need_d)
                st = "fail" if ed < so + bt + hmax + wall else "warn"
                checks.append({"key": "height", "name": "高度方向", "status": st, "detail": dt, "values": {"need_d": round(need_d, 2), "depth": ed, "hmax": hmax}})
                warnings.append(dt)
            else:
                checks.append({"key": "height", "name": "高度方向", "status": "ok",
                               "detail": "最高器件 %.1f mm，含板厚与顶壁共需 %.1f mm ≤ 外壳深度 %.1f mm" % (hmax, need_d, ed),
                               "values": {"need_d": round(need_d, 2), "depth": ed, "hmax": hmax}})
            # 螺丝柱高度建议 = 外壳内深 - 板厚 - 最高器件 - 1.0 间隙（或不小于 standoff）
            rec_so = max(0.0, round(ed - wall - 1.0 - bt - hmax, 1))
            if standoff is not None:
                checks.append({"key": "standoff_h", "name": "螺丝柱高度", "status": "ok" if so <= rec_so + 1e-6 or rec_so < 0 else "warn",
                               "detail": "设定螺丝柱 %.1f mm，按顶面留 1.0 mm 余量建议 ≤ %.1f mm" % (so, max(0.0, rec_so)),
                               "values": {"standoff": so, "recommend_max": rec_so}})

    # ② 边沿连接器 → 侧壁开孔建议
    x0, y0 = board["min"]
    x1, y1 = board["max"]
    for fp in pcb["footprints"]:
        if not _CONN_RE.match(fp["ref"] or "") and "conn" not in (fp["lib"] + " " + fp["value"]).lower():
            continue
        px, py = fp["x"], fp["y"]
        d_left, d_right, d_top, d_bottom = px - x0, x1 - px, py - y0, y1 - py
        # 焊盘是否接近板边
        dists = {"left": d_left - fp["w"] / 2.0, "right": d_right - fp["w"] / 2.0,
                 "top": d_top - fp["h"] / 2.0, "bottom": d_bottom - fp["h"] / 2.0}
        side = min(dists, key=dists.get)
        if dists[side] > 6.0:
            continue
        cw = fp["w"] + 1.0
        ch = fp["height"] + 0.5
        # 开孔位置：沿板边方向中心坐标（相对板中心 / 外壳中心），垂直方向为板面 + height/2
        along = (px - cx) if side in ("left", "right") else (py - cy)
        cutouts.append({"ref": fp["ref"], "value": fp["value"], "side": side, "lib": fp["lib"], "center_along": round(along, 2),
                        "width": round(cw, 2), "height": round(ch, 2), "z_center": round(bt + fp["height"] / 2.0, 2),
                        "dist_to_edge": round(dists[side], 2),
                        "note": "%s 靠 %s 边 %.1f mm → 在对应侧壁开 %.1f×%.1f 的矩形孔，中心偏移 %.1f，底面中心距板底 %.1f mm"
                                % (fp["ref"], {"left": "左", "right": "右", "top": "上", "bottom": "下"}[side],
                                   max(0.0, dists[side]), cw, ch, along, bt + fp["height"] / 2.0)})

    # ③ 安装孔 / 螺丝柱定位
    holes = pcb.get("holes") or []
    for h in holes:
        lx = h["x"] - x0
        ly = h["y"] - y0
        d = h["d"] or 3.2
        # 推荐螺丝规格
        if d <= 2.4:
            screw, boss_d = "M2", 5.0
        elif d <= 2.9:
            screw, boss_d = "M2.5", 6.0
        elif d <= 3.5:
            screw, boss_d = "M3", 7.5
        elif d <= 4.5:
            screw, boss_d = "M4", 10.0
        else:
            screw, boss_d = "M5", 12.0
        standoffs.append({"ref": h["ref"], "x": round(lx, 2), "y": round(ly, 2), "hole_d": d, "screw": screw,
                          "boss_d": boss_d, "outer_d": round(boss_d + 3.0, 1),
                          "board_center_dx": round(h["x"] - cx, 2), "board_center_dy": round(h["y"] - cy, 2),
                          "note": "螺丝柱中心 (%.1f, %.1f)（自板左边/下边起），%s 通孔 Ø%.1f，柱体外径 %.1f / 底径 %.1f mm"
                                  % (lx, ly, screw, d, boss_d + 3.0, boss_d)})
    if holes:
        checks.append({"key": "mount", "name": "安装孔", "status": "ok",
                       "detail": "共 %d 个安装孔，已给出 %s 螺丝柱定位与外径建议" % (len(holes), "、".join(sorted({s["screw"] for s in standoffs}))),
                       "values": {"count": len(holes)}})
    else:
        checks.append({"key": "mount", "name": "安装孔", "status": "warn", "detail": "未检测到 np_thru_hole 安装孔，建议至少布置 2~4 个螺丝柱", "values": {"count": 0}})
        warnings.append("PCB 上没有安装孔，外壳固定建议在四角添加 M3 螺丝柱")
    # 器件距边检查
    near = [f for f in pcb["footprints"] if f.get("edge_dist") is not None and f["edge_dist"] < 0.3 and f["npth"] == 0]
    if near:
        dt = "%d 个器件贴边（距边 <0.3 mm）：%s；如非边沿连接器，V-cut/铣边可能伤及焊盘" % (len(near), "、".join(f["ref"] for f in near[:6]))
        checks.append({"key": "edge", "name": "器件边距", "status": "warn", "detail": dt, "values": {"count": len(near)}})
        warnings.append(dt)
    ok = all(c["status"] != "fail" for c in checks)
    return {"ok": ok, "board": board, "enclosure": enc, "wall": wall, "clearance": clearance, "standoff": standoff,
            "checks": checks, "cutouts": cutouts, "standoffs": standoffs, "warnings": warnings,
            "stats": pcb["stats"], "summary": {"ok": sum(1 for c in checks if c["status"] == "ok"),
                                               "warn": sum(1 for c in checks if c["status"] == "warn"),
                                               "fail": sum(1 for c in checks if c["status"] == "fail")}}


def _arc3(a, m, b):
    """三点圆弧 → (圆心, 半径, 起始角, 终止角)，按逆时针从 a 经 m 到 b（ezdxf 约定）。"""
    ax, ay = a
    mx, my = m
    bx, by = b
    d = 2.0 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    if abs(d) < 1e-9:
        return None
    a2, m2, b2 = ax * ax + ay * ay, mx * mx + my * my, bx * bx + by * by
    ux = (a2 * (my - by) + m2 * (by - ay) + b2 * (ay - my)) / d
    uy = (a2 * (bx - mx) + m2 * (ax - bx) + b2 * (mx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0 = math.degrees(math.atan2(ay - uy, ax - ux)) % 360.0
    am = math.degrees(math.atan2(my - uy, mx - ux)) % 360.0
    a1 = math.degrees(math.atan2(by - uy, bx - ux)) % 360.0
    if not (a0 <= am <= a1 if a0 <= a1 else (am >= a0 or am <= a1)):
        a0, a1 = a1, a0
    return (ux, uy), r, a0, a1


def board_to_dxf(pcb: dict) -> str:
    """板框 DXF：OUTLINE 板边 / HOLES 孔 / PADS 焊盘 / SILK 位号。"""
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.layers.add("OUTLINE", color=7)
    doc.layers.add("HOLES", color=1)
    doc.layers.add("PADS", color=4)
    doc.layers.add("SILK", color=3)
    msp = doc.modelspace()
    for g in pcb.get("outline") or []:
        k = g["kind"]
        if k == "line":
            msp.add_line(g["a"], g["b"], dxfattribs={"layer": "OUTLINE"})
        elif k == "circle":
            msp.add_circle(g["c"], g["r"], dxfattribs={"layer": "OUTLINE"})
        elif k == "arc":
            arc = _arc3(g["a"], g["m"], g["b"])
            if arc:
                msp.add_arc(arc[0], arc[1], arc[2], arc[3], dxfattribs={"layer": "OUTLINE"})
        elif k == "poly":
            msp.add_lwpolyline(g["pts"], close=True, dxfattribs={"layer": "OUTLINE"})
    for h in pcb.get("holes") or []:
        msp.add_circle((h["x"], h["y"]), (h["d"] or 3.2) / 2.0, dxfattribs={"layer": "HOLES"})
    for fp in pcb.get("footprints") or []:
        r = fp["rect"]
        msp.add_lwpolyline([(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], close=True,
                           dxfattribs={"layer": "PADS"})
        for pd in fp.get("pad_list") or []:
            if pd["type"] == "np_thru_hole":
                continue
            msp.add_lwpolyline([(pd["x"] - pd["w"] / 2, pd["y"] - pd["h"] / 2), (pd["x"] + pd["w"] / 2, pd["y"] - pd["h"] / 2),
                                (pd["x"] + pd["w"] / 2, pd["y"] + pd["h"] / 2), (pd["x"] - pd["w"] / 2, pd["y"] + pd["h"] / 2)],
                               close=True, dxfattribs={"layer": "PADS"})
        msp.add_text(fp["ref"], dxfattribs={"layer": "SILK", "height": 1.0}).set_placement((fp["x"], fp["y"]))
    b = pcb["board"]
    msp.add_text("PCB %.1f x %.1f mm  T=%.1f" % (b["w"], b["h"], b["thickness"]),
                 dxfattribs={"layer": "SILK", "height": 2.0}).set_placement((b["min"][0], b["min"][1] + b["h"] + 3.0))
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()


def board_to_svg(pcb: dict, title: str = "PCB 板框图") -> str:
    b = pcb["board"]
    x0, y0 = b["min"]
    w, h = b["w"], b["h"]
    scale = min(820.0 / max(w, 1.0), 500.0 / max(h, 1.0), 10.0)
    pw, ph = w * scale, h * scale
    W, H = max(pw + 120.0, 520.0), ph + 150.0
    ox, oy = 50.0, 60.0

    def P(x, y):
        return ox + (x - x0) * scale, oy + ph - (y - y0) * scale

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.0f %.0f">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<text x="20" y="28" font-family="sans-serif" font-size="16" fill="#0f172a">%s · %.1f × %.1f mm · 厚 %.1f</text>' % (title, w, h, b["thickness"])]
    # 板框
    for g in pcb.get("outline") or []:
        k = g["kind"]
        if k == "line":
            a, c = P(*g["a"]), P(*g["b"])
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#0f172a" stroke-width="1.6"/>' % (a[0], a[1], c[0], c[1]))
        elif k == "circle":
            cc = P(*g["c"])
            out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="none" stroke="#0f172a" stroke-width="1.4"/>' % (cc[0], cc[1], g["r"] * scale))
        elif k == "poly":
            pts = [P(*p) for p in g["pts"]]
            out.append('<polygon points="%s" fill="none" stroke="#0f172a" stroke-width="1.6"/>' % " ".join("%.1f,%.1f" % p for p in pts))
    if not pcb.get("outline"):
        a, c = P(x0, y0 + h), P(x0 + w, y0)
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="#0f172a" stroke-width="1.6"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1]))
    # 封装
    for fp in pcb.get("footprints") or []:
        r = fp["rect"]
        a, c = P(r[0], r[3]), P(r[2], r[1])
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#dbeafe" fill-opacity="0.55" stroke="#2563eb" stroke-width="0.8"/>' % (a[0], a[1], max(1.0, c[0] - a[0]), max(1.0, c[1] - a[1])))
        cc = P(fp["x"], fp["y"])
        out.append('<text x="%.2f" y="%.2f" text-anchor="middle" font-family="sans-serif" font-size="%.1f" fill="#1e3a8a">%s</text>'
                   % (cc[0], cc[1] + 3, max(6.0, min(12.0, scale * 0.9)), fp["ref"]))
    for hh in pcb.get("holes") or []:
        cc = P(hh["x"], hh["y"])
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="#ffffff" stroke="#dc2626" stroke-width="1.2"/>' % (cc[0], cc[1], max(1.5, hh["d"] / 2.0 * scale)))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#dc2626" stroke-width="0.6"/>' % (cc[0] - 4, cc[1], cc[0] + 4, cc[1]))
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#dc2626" stroke-width="0.6"/>' % (cc[0], cc[1] - 4, cc[0], cc[1] + 4))
    # 尺寸
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#64748b" stroke-width="1"/>' % (ox, oy + ph + 24, ox + pw, oy + ph + 24))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#334155">%.1f</text>' % (ox + pw / 2, oy + ph + 40, w))
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#64748b" stroke-width="1"/>' % (ox - 22, oy, ox - 22, oy + ph))
    out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#334155" transform="rotate(-90 %.1f %.1f)">%.1f</text>' % (ox - 30, oy + ph / 2, ox - 30, oy + ph / 2, h))
    st = pcb["stats"]
    out.append('<text x="%.1f" y="%.1f" font-family="sans-serif" font-size="12" fill="#475569">封装 %d · 焊盘 %d（SMD %d / THT %d）· 安装孔 %d · 网络 %d · 最高器件 %.1f mm</text>'
               % (20, H - 12, st["footprints"], st["pads"], st["smd"], st["tht"], st["holes"], st["nets"], st["height_max"]))
    out.append("</svg>")
    return "\n".join(out)


def demo_pcb() -> str:
    """用于自检/演示的最小两封装 PCB（60×40 mm，两处 M3 安装孔，一个边沿 USB 连接器）。"""
    return """(kicad_pcb (version 20221018) (generator pcbnew)
  (general (thickness 1.6))
  (gr_rect (start 0 0) (end 60 40) (stroke (width 0.1)) (layer "Edge.Cuts"))
  (gr_circle (center 52 34) (end 53.6 34) (layer "Edge.Cuts"))
  (footprint "MountingHole:MountingHole_3.2mm_M3" (layer "F.Cu") (at 4 4)
    (property "Reference" "H1") (property "Value" "M3")
    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask")))
  (footprint "MountingHole:MountingHole_3.2mm_M3" (layer "F.Cu") (at 56 36)
    (property "Reference" "H2") (property "Value" "M3")
    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask")))
  (footprint "Connector_USB:USB_B_Micro" (layer "F.Cu") (at 30 37)
    (property "Reference" "J1") (property "Value" "USB_B_Micro")
    (pad "1" smd rect (at -1 0) (size 1 2) (layers "F.Cu") (net 1 "VBUS"))
    (pad "2" smd rect (at 0 0) (size 1 2) (layers "F.Cu") (net 2 "D-"))
    (pad "3" smd rect (at 1 0) (size 1 2) (layers "F.Cu") (net 3 "D+"))
    (pad "4" smd rect (at 2 0) (size 1 2) (layers "F.Cu") (net 4 "GND"))
    (pad "5" smd rect (at 3 0) (size 1 2) (layers "F.Cu") (net 4 "GND")))
  (footprint "Resistor_SMD:R_0603" (layer "F.Cu") (at 20 20 90)
    (property "Reference" "R1") (property "Value" "10k")
    (pad "1" smd roundrect (at -0.8 0 90) (size 0.9 0.95) (layers "F.Cu") (net 1 "VBUS"))
    (pad "2" smd roundrect (at 0.8 0 90) (size 0.9 0.95) (layers "F.Cu") (net 2 "D-")))
  (footprint "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm" (layer "F.Cu") (at 40 20)
    (property "Reference" "C1") (property "Value" "100uF")
    (pad "1" thru_hole rect (at -1.75 0) (size 1.8 1.8) (drill 1.0) (layers "*.Cu") (net 1 "VBUS"))
    (pad "2" thru_hole circle (at 1.75 0) (size 1.8 1.8) (drill 1.0) (layers "*.Cu") (net 4 "GND")))
)
"""
