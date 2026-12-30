# -*- coding: utf-8 -*-
"""2D 工程图 DXF 导出（R2010 / AC1024，单位 mm，1:1 实尺）。

与 drawing.svg 使用同一份数据（drawing.json 投影 + 几何元数据 + 外观方案 spec），
输出为 CAD 原生可编辑图纸：
  - 模型空间 1:1 实尺，四视图按第三角投影对齐：主视图、上方俯视图、右侧右视图、右上等轴测
  - 图层：OUTLINE 可见轮廓 / HIDDEN 虚线 / CENTER 点划中心线 / DIM 真实 DIMENSION 标注 /
          CALLOUT 孔·凸台引出标注 / PCB 电路板示意 / TEXT 视图名 / FRAME 图框与标题栏
  - 尺寸为真正的 DIMENSION 实体，可在 AutoCAD / 中望 / 浩辰 中直接量取与改样式
DWG 为 Autodesk 私有二进制格式，无法用开源库直接写出；可用 CAD 打开本 DXF 另存为 DWG。
"""
import io
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .drawing import VIEWS, _truncate, _view_extent, fmt_n, prepare_spec


def _tw(s, h):
    """DXF 文字宽度估计：TrueType 字高为字高（约 0.7em），中文宽约 1.42×字高，西文约 0.78×字高。"""
    w = 0.0
    for ch in str(s):
        cp = ord(ch)
        if cp > 0x2E7F:
            w += h * 1.42
        elif ch == " ":
            w += h * 0.45
        elif ch in "Ø×±°":
            w += h * 1.0
        else:
            w += h * 0.78
    return w


def _fit(s, h, max_w):
    """按 DXF 实际字宽截断文字。"""
    return _truncate(s, h * 1.42, max_w)

STYLE = "CN"
FONT_FILE = "simsun.ttc"
DIMSTYLE = "CF_DIM"
LT_DASH = "CF_DASH"
LT_CENTER = "CF_CENTER"

# (图层名, ACI 颜色, 线型, 线宽 1/100 mm)
LAYERS = [
    ("OUTLINE", 7, "Continuous", 50),
    ("HIDDEN", 8, LT_DASH, 18),
    ("CENTER", 1, LT_CENTER, 13),
    ("DIM", 3, "Continuous", 13),
    ("CALLOUT", 30, "Continuous", 18),
    ("PCB", 6, LT_DASH, 18),
    ("TEXT", 7, "Continuous", 18),
    ("FRAME", 7, "Continuous", 25),
]


def _make_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4     # 毫米
    doc.header["$MEASUREMENT"] = 1  # 公制
    doc.header["$LTSCALE"] = 1.0
    doc.header["$LWDISPLAY"] = 1
    doc.header["$TEXTSTYLE"] = STYLE
    doc.styles.add(STYLE, font=FONT_FILE)
    doc.linetypes.add(LT_DASH, pattern=[4.0, 2.5, -1.5], description="Owl-cad dashed __ __ __")
    doc.linetypes.add(LT_CENTER, pattern=[12.0, 7.0, -1.5, 1.0, -1.5], description="Owl-cad center ____ _ ____")
    for lname, color, lt, lw in LAYERS:
        doc.layers.add(lname, color=color, linetype=lt, lineweight=lw)
    doc.dimstyles.add(DIMSTYLE, dxfattribs={
        "dimtxt": 3.5,      # 文字高度（render 时按零件尺寸再覆盖）
        "dimasz": 2.5,      # 箭头大小
        "dimexo": 1.5,      # 尺寸界线偏移
        "dimexe": 1.5,      # 尺寸界线超出量
        "dimgap": 1.0,      # 文字与尺寸线间距
        "dimtad": 1,        # 文字位于尺寸线上方
        "dimdec": 2,        # 小数位
        "dimzin": 8,        # 去掉多余的尾随 0
        "dimlfac": 1.0,
        "dimscale": 1.0,
        "dimtofl": 1,
        "dimtxsty": STYLE,
    })
    return doc


def _view_extents(meta, proj):
    ext = {}
    for v in VIEWS:
        k = v["key"]
        umin, umax, vmin, vmax, has_proj = _view_extent(k, meta, proj.get(k))
        ext[k] = (float(umin), float(umax), float(vmin), float(vmax), bool(has_proj))
    return ext


def render_drawing_dxf(proj, meta, spec=None, product=None, doc_no=None, category_name=None) -> str:
    """生成 2D 工程图 DXF 文本（R2010, UTF-8）。参数含义同 render_drawing_svg。"""
    meta = meta or {}
    proj = proj or {}
    spec, name = prepare_spec(meta, spec, product, category_name)
    doc_no = doc_no or spec.get("docNo") or "CADFORGE-AUTO"

    doc = _make_doc()
    msp = doc.modelspace()

    ext = _view_extents(meta, proj)
    W = {k: max(ext[k][1] - ext[k][0], 1e-6) for k in ext}
    H = {k: max(ext[k][3] - ext[k][2], 1e-6) for k in ext}
    maxdim = max(W["front"], W["right"], H["front"], H["top"], 1.0)
    th = max(1.0, min(3.5, maxdim / 28.0))   # 文字/标注基高随零件尺寸自适应
    dim_off = th * 4.0
    gap = max(36.0, dim_off * 2.6, 0.55 * maxdim)

    # ── 视图摆放（1:1 实尺，第三角投影：俯视在主视上方、右视在主视右侧、等轴测在右上） ──
    cx = {"front": 0.0, "top": 0.0, "right": W["front"] / 2 + gap + W["right"] / 2}
    cy = {"front": 0.0, "right": 0.0, "top": H["front"] / 2 + gap + H["top"] / 2}
    cx["iso"] = cx["right"]
    cy["iso"] = cy["top"]
    mid = {k: ((ext[k][0] + ext[k][1]) / 2.0, (ext[k][2] + ext[k][3]) / 2.0) for k in ext}

    def tp(key, u, v):
        return (cx[key] + (u - mid[key][0]), cy[key] + (v - mid[key][1]))

    # 画面范围跟踪（含标注、引线文字），用于自动生成图框
    bx0 = min(cx[k] - W[k] / 2 for k in ext)
    bx1 = max(cx[k] + W[k] / 2 for k in ext)
    by0 = min(cy[k] - H[k] / 2 for k in ext)
    by1 = max(cy[k] + H[k] / 2 for k in ext)

    def grow(x0, y0, x1=None, y1=None):
        nonlocal bx0, bx1, by0, by1
        if x1 is None:
            x1 = x0
        if y1 is None:
            y1 = y0
        bx0 = min(bx0, x0, x1)
        bx1 = max(bx1, x0, x1)
        by0 = min(by0, y0, y1)
        by1 = max(by1, y0, y1)

    def text(s, x, y, height=None, layer="TEXT", align=TextEntityAlignment.LEFT, rot=0.0):
        t = msp.add_text(str(s), dxfattribs={
            "layer": layer, "style": STYLE, "height": height or th, "rotation": rot,
        })
        t.set_placement((x, y), align=align)
        return t

    # ── 视图线框 ──
    for vdef in VIEWS:
        key = vdef["key"]
        vp = proj.get(key) or {}
        for layer_name, xkey in (("HIDDEN", "hidden"), ("OUTLINE", "visible")):
            for poly in (vp.get(xkey) or [])[:1500]:
                if not isinstance(poly, (list, tuple)) or len(poly) < 2:
                    continue
                pts = []
                for p in poly:
                    try:
                        pts.append(tp(key, float(p[0]), float(p[1])))
                    except (TypeError, ValueError, IndexError):
                        pts = []
                        break
                if len(pts) >= 2:
                    msp.add_lwpolyline(pts, format="xy", dxfattribs={"layer": layer_name})
        # 视图名（视图上方居中）
        title = vdef["title"]
        ty = cy[key] + H[key] / 2 + th * 1.9
        text(title, cx[key], ty, height=th * 1.35, align=TextEntityAlignment.MIDDLE_CENTER)
        tw = _tw(title, th * 1.35)
        grow(cx[key] - tw / 2, ty, cx[key] + tw / 2, ty)

    # ── 尺寸标注（真实 DIMENSION 实体） ──
    def linear_dim(p1, p2, base, angle, label):
        d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle=DIMSTYLE,
                               text=label + " <>", dxfattribs={"layer": "DIM"},
                               override={"dimtxt": round(th, 3), "dimasz": round(th * 0.72, 3),
                                         "dimexo": round(th * 0.45, 3), "dimexe": round(th * 0.45, 3),
                                         "dimgap": round(th * 0.3, 3)})
        d.render()

    for key in ("front", "top", "right"):
        e = ext[key]
        x0_, y0_ = tp(key, e[0], e[2])   # 左下
        x1_, y1_ = tp(key, e[1], e[3])   # 右上
        lab_w = "长" if key in ("front", "top") else "宽"
        lab_h = "高" if key in ("front", "right") else "宽"
        linear_dim((x0_, y0_), (x1_, y0_), ((x0_ + x1_) / 2, y0_ - dim_off), 0, lab_w)
        linear_dim((x1_, y0_), (x1_, y1_), (x1_ + dim_off, (y0_ + y1_) / 2), 90, lab_h)
        grow(x0_, y0_ - dim_off - th * 2.4)
        grow(x1_ + dim_off + th * 2.4, y0_, x1_ + dim_off + th * 2.4, y1_)

    bbox = meta.get("bbox") or []
    if len(bbox) >= 3:
        lab = "外形 %s × %s × %s mm" % (fmt_n(bbox[0]), fmt_n(bbox[1]), fmt_n(bbox[2]))
        iy = cy["iso"] - H["iso"] / 2 - th * 2.4
        text(lab, cx["iso"], iy, height=th * 1.15, align=TextEntityAlignment.MIDDLE_CENTER)
        lw_ = _tw(lab, th * 1.15)
        grow(cx["iso"] - lw_ / 2, iy, cx["iso"] + lw_ / 2, iy)

    # ── 中心线 ──
    for ct in spec.get("centers") or []:
        if not isinstance(ct, dict):
            continue
        key = ct.get("view")
        if key not in ext:
            continue
        try:
            u, v, d = float(ct.get("u")), float(ct.get("v")), float(ct.get("d") or 0)
        except (TypeError, ValueError):
            continue
        x, y = tp(key, u, v)
        if not (cx[key] - W[key] / 2 - 1 <= x <= cx[key] + W[key] / 2 + 1
                and cy[key] - H[key] / 2 - 1 <= y <= cy[key] + H[key] / 2 + 1):
            continue
        r = max(d / 2.0, 0.5)
        el = min(r + max(1.5, th * 0.9), maxdim * 0.6 + th)
        msp.add_line((x - el, y), (x + el, y), dxfattribs={"layer": "CENTER"})
        msp.add_line((x, y - el), (x, y + el), dxfattribs={"layer": "CENTER"})

    # ── 引出标注（孔/凸台） ──
    for co in spec.get("callouts") or []:
        if not isinstance(co, dict):
            continue
        key = co.get("view")
        if key not in ext or not co.get("text"):
            continue
        try:
            u, v = float(co.get("u") or 0), float(co.get("v") or 0)
        except (TypeError, ValueError):
            continue
        try:
            du, dv = float(co.get("dx")), float(co.get("dy"))
            if not (math.isfinite(du) and math.isfinite(dv)):
                raise ValueError
        except (TypeError, ValueError):
            du, dv = th * 4.5, th * 3.5
        x, y = tp(key, u, v)
        lx, ly = tp(key, u + du, v + dv)
        txt = str(co.get("text"))
        ch = th * 0.95
        lw_ = _tw(txt, ch)
        msp.add_line((x, y), (lx, ly), dxfattribs={"layer": "CALLOUT"})
        msp.add_circle((x, y), radius=max(0.7, th * 0.3), dxfattribs={"layer": "CALLOUT"})
        if du >= 0:
            text(txt, lx + th * 0.6, ly, height=ch, layer="CALLOUT", align=TextEntityAlignment.MIDDLE_LEFT)
            grow(lx, ly - th, lx + th * 0.6 + lw_, ly + th)
        else:
            text(txt, lx - th * 0.6, ly, height=ch, layer="CALLOUT", align=TextEntityAlignment.MIDDLE_RIGHT)
            grow(lx - th * 0.6 - lw_, ly - th, lx, ly + th)

    # ── PCB 示意（可选） ──
    pcb = spec.get("pcb")
    if isinstance(pcb, dict):
        try:
            lp, wp_ = float(pcb.get("length") or 0), float(pcb.get("width") or 0)
        except (TypeError, ValueError):
            lp = wp_ = 0.0
    else:
        lp = wp_ = 0.0
    if lp > 0 and wp_ > 0:
        ox, oy = float(pcb.get("offset_x") or 0), float(pcb.get("offset_y") or 0)
        corners = [tp("top", ox - lp / 2, oy - wp_ / 2), tp("top", ox + lp / 2, oy - wp_ / 2),
                   tp("top", ox + lp / 2, oy + wp_ / 2), tp("top", ox - lp / 2, oy + wp_ / 2)]
        msp.add_lwpolyline(corners, format="xy", close=True, dxfattribs={"layer": "PCB"})
        for hh in pcb.get("mounting_holes") or []:
            if not isinstance(hh, dict):
                continue
            try:
                hx, hy = tp("top", ox + float(hh.get("x") or 0), oy + float(hh.get("y") or 0))
                hr = max(float(hh.get("d") or 3.2) / 2.0, 0.3)
            except (TypeError, ValueError):
                continue
            msp.add_circle((hx, hy), radius=hr, dxfattribs={"layer": "PCB"})
        for cn in pcb.get("connectors") or []:
            if not isinstance(cn, dict):
                continue
            try:
                pos = float(cn.get("pos") or 0)
            except (TypeError, ValueError):
                pos = 0.0
            edge = str(cn.get("edge") or "").strip().upper()
            if edge == "+X":
                gx, gy = ox + lp / 2, oy + pos
            elif edge == "-X":
                gx, gy = ox - lp / 2, oy + pos
            elif edge == "+Y":
                gx, gy = ox + pos, oy + wp_ / 2
            else:
                gx, gy = ox + pos, oy - wp_ / 2
            gxp, gyp = tp("top", gx, gy)
            msp.add_circle((gxp, gyp), radius=max(0.8, th * 0.4), dxfattribs={"layer": "PCB"})
            lab = str(cn.get("name") or "接口") + (
                (" " + fmt_n(cn.get("w")) + "×" + fmt_n(cn.get("h"))) if cn.get("w") else "")
            ly_ = gyp + (-th * 1.8 if edge == "+Y" else th * 1.8)
            text(lab, gxp, ly_, height=th * 0.85, layer="PCB", align=TextEntityAlignment.MIDDLE_CENTER)
            lw_ = _tw(lab, th * 0.85)
            grow(gxp - lw_ / 2, ly_ - th, gxp + lw_ / 2, ly_ + th)
        lab = "PCB %s × %s × %s" % (fmt_n(lp), fmt_n(wp_), fmt_n(pcb.get("thickness") or 1.6))
        text(lab, cx["top"] - W["top"] / 2, cy["top"] + H["top"] / 2 + th * 0.9, height=th * 0.9, layer="PCB")
        zb = pcb.get("z_bottom")
        try:
            zb = float(zb) if zb is not None else None
        except (TypeError, ValueError):
            zb = None
        if zb is not None:
            for k in ("front", "right"):
                e = ext[k]
                xa, ya = tp(k, e[0], zb)
                xb, yb = tp(k, e[1], zb)
                msp.add_line((xa, ya), (xb, yb), dxfattribs={"layer": "PCB"})
                text("PCB 底面 z=" + fmt_n(zb), xa + th * 0.5, ya + th * 0.75, height=th * 0.85, layer="PCB")

    # ── 图框 + 标题栏 + 说明 ──
    margin = max(12.0, th * 3.5)
    tb_w = max(180.0, th * 52.0)
    row_h = [th * 4.0, th * 3.2, th * 3.2]
    tb_h = sum(row_h)
    fx0 = bx0 - margin
    fx1 = max(bx1 + margin, fx0 + tb_w + margin * 2)
    fy1 = by1 + margin
    tb_top = by0 - margin
    tb_bot = tb_top - tb_h
    fy0 = tb_bot - margin * 0.5

    msp.add_lwpolyline([(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1)], format="xy", close=True,
                       dxfattribs={"layer": "FRAME"})

    tx1, tx0 = fx1, fx1 - tb_w
    ty1, ty0 = tb_top, tb_bot
    msp.add_lwpolyline([(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)], format="xy", close=True,
                       dxfattribs={"layer": "FRAME"})
    r2_free = max(tb_w - (18 + 64 + 18 + 22 + 18), th * 6)
    rows = [
        [("产品名称", th * 7.5, name, tb_w - th * 7.5)],
        [("图号", th * 5.2, doc_no, tb_w * 0.36), ("比例", th * 5.2, "1:1", th * 6.5),
         ("单位", th * 5.2, "mm", max(tb_w - th * 5.2 * 3 - tb_w * 0.36 - th * 6.5, r2_free))],
        [("投影法", th * 6.5, "第三角投影", th * 15.0), ("一般公差", th * 8.5, "±0.1 mm", 0)],
    ]
    # 行末单元格宽度补齐到标题栏宽度
    for row in rows:
        used = sum(lw_ + vw_ for _, lw_, _, vw_ in row)
        if used < tb_w - 0.01:
            l, lw_, v, vw_ = row[-1]
            row[-1] = (l, lw_, v, vw_ + (tb_w - used))
    yy = ty1
    for r, row in enumerate(rows):
        rh = row_h[r]
        if r > 0:
            msp.add_line((tx0, yy), (tx1, yy), dxfattribs={"layer": "FRAME"})
        xx = tx0
        for (label, lw_, value, vw_) in row:
            if xx > tx0 + 0.01 and xx < tx1 - 0.01:
                msp.add_line((xx, yy), (xx, yy - rh), dxfattribs={"layer": "FRAME"})
            sep = xx + lw_
            if sep < tx1 - 0.01:
                msp.add_line((sep, yy), (sep, yy - rh), dxfattribs={"layer": "FRAME"})
            text(label, xx + lw_ / 2, yy - rh / 2, height=th * 0.78, align=TextEntityAlignment.MIDDLE_CENTER)
            text(_fit(value, th, max(vw_ - th * 1.5, th * 2)), sep + th * 0.5, yy - rh / 2, height=th,
                 align=TextEntityAlignment.MIDDLE_LEFT)
            xx += lw_ + vw_
        yy -= rh

    notes = [str(n) for n in (spec.get("notes") if isinstance(spec.get("notes"), list) else [])][:4]
    notes_w = (tx0 - th * 2.5) - (fx0 + th * 2.5)
    if notes and notes_w > th * 10:
        ny = tb_top - th * 1.3
        for i, n in enumerate(notes):
            prefix = "说明：" if i == 0 else "　　　"
            text(_fit(prefix + n, th * 0.85, notes_w), fx0 + th * 2.5, ny, height=th * 0.85,
                 align=TextEntityAlignment.MIDDLE_LEFT)
            ny -= th * 1.9

    # 初始视图 = 整张图纸
    try:
        doc.set_modelspace_vport(height=(fy1 - fy0) * 1.06, center=((fx0 + fx1) / 2, (fy0 + fy1) / 2))
    except Exception:  # noqa: BLE001
        pass
    # ezdxf 写入时会用 modelspace 的 extmin/extmax/limmin/limmax 覆盖 header 中的默认 ±1e20
    try:
        msp.dxf.extmin = (fx0 - 5.0, fy0 - 5.0, 0.0)
        msp.dxf.extmax = (fx1 + 5.0, fy1 + 5.0, 0.0)
        msp.dxf.limmin = (fx0, fy0)
        msp.dxf.limmax = (fx1, fy1)
        doc.header["$EXTMIN"] = msp.dxf.extmin
        doc.header["$EXTMAX"] = msp.dxf.extmax
        doc.header["$LIMMIN"] = msp.dxf.limmin
        doc.header["$LIMMAX"] = msp.dxf.limmax
    except Exception:  # noqa: BLE001
        pass

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue()
