# -*- coding: utf-8 -*-
"""按需导出：工程图 PDF / 3MF / BOM CSV / 一键打包 ZIP / 项目备份 JSON。"""
from __future__ import annotations

import csv
import io
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import materials, threemf
from .categories import get_category
from .models import Version
from .service import load_json, version_dir


# ─────────────────────────── 工程图 DXF / PDF ───────────────────────────

def name_stamp(cache: Path) -> Path:
    """工程图缓存对应的项目名称标记文件（项目重命名后自动失效重绘）。"""
    return cache.with_name(cache.name + ".name")


def stamp_matches(cache: Path, name: str) -> bool:
    try:
        return name_stamp(cache).read_text(encoding="utf-8") == (name or "")
    except OSError:
        return False


def write_stamp(cache: Path, name: str) -> None:
    try:
        name_stamp(cache).write_text(name or "", encoding="utf-8")
    except OSError:
        pass


def _render_dxf(p, v: Version, proj_path: Path) -> str:
    from .drawing_dxf import render_drawing_dxf

    proj = load_json(proj_path.read_text(encoding="utf-8"), {})
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    spec = load_json(v.spec, None) or load_json(p.spec, None) or {}
    cat = get_category(p.category)
    doc_no = "CF-%s-V%d" % (p.id[:6].upper(), v.version)
    # 图纸标题栏统一使用项目名称，与工作台 / 3D 视区保持一致（忽略旧的外观方案产品名）
    return render_drawing_dxf(proj, meta, spec=spec, product=p.name,
                              doc_no=doc_no, category_name=cat["name"])


def ensure_drawing_dxf(pid: str, version: int, p, v: Version) -> Path | None:
    d = version_dir(pid, version)
    proj_path = d / "drawing.json"
    if not proj_path.is_file():
        return None
    cache = d / "drawing.dxf"
    need = True
    if cache.is_file():
        try:
            need = cache.stat().st_mtime < proj_path.stat().st_mtime or not stamp_matches(cache, p.name)
        except OSError:
            need = True
    if need:
        content = _render_dxf(p, v, proj_path)
        try:
            cache.write_text(content, encoding="utf-8")
            write_stamp(cache, p.name)
        except OSError:
            pass
    return cache if cache.is_file() else None


def dxf_to_pdf(dxf_path, pdf_path) -> bool:
    """用 ezdxf + matplotlib 把 DXF 渲染为矢量 PDF（先写临时文件再原子替换）。失败返回 False。"""
    dxf_path = Path(dxf_path)
    pdf_path = Path(pdf_path)
    fig = None
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt
        import ezdxf
        from ezdxf import bbox as ezbbox
        from ezdxf.addons.drawing import Frontend, RenderContext
        from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
        from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

        # 中文字体回退（Linux 服务器常用文泉驿/思源，Windows 用微软雅黑/黑体）
        plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
                                           "Microsoft YaHei", "SimHei", "PingFang SC", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        doc = ezdxf.readfile(str(dxf_path))
        # 字体回退：DXF 样式里引用的 TTF 本机缺失（如服务器无 simsun.ttc）时，替换为可用的中文矢量字体，
        # 且优先选覆盖 Ø / ² / ³ 等符号的字体，避免渲染成方框（不修改原始 DXF 文件）。
        try:
            from ezdxf.fonts import fonts as ezfonts
            fm = ezfonts.font_manager
            cjk_fonts = ["wqy-zenhei.ttc", "msyh.ttc", "simsun.ttc", "NotoSansCJK-Regular.ttc",
                         "NotoSansCJKsc-Regular.otf", "NotoSansSC-Regular.otf", "DroidSansFallbackFull.ttf"]
            fallback = next((f for f in cjk_fonts if fm.has_font(f)), None)
            if fallback:
                for st in doc.styles:
                    fname = str(st.dxf.get("font", "") or "")
                    if fname.lower().endswith((".ttf", ".ttc", ".otf")) and not fm.has_font(fname):
                        st.dxf.font = fallback
        except Exception:  # noqa: BLE001
            pass
        msp = doc.modelspace()
        ext = ezbbox.extents(msp)
        if not ext.has_data:
            return False
        w_mm = max(float(ext.size.x), 10.0)
        h_mm = max(float(ext.size.y), 10.0)
        # 限制到最大 24 英寸边长
        scale = min(1.0 / 25.4, 24.0 / max(w_mm, h_mm))
        fig = plt.figure(figsize=(max(w_mm * scale, 2.0), max(h_mm * scale, 2.0)), dpi=200)
        ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
        ax.set_facecolor("white")
        ax.axis("off")
        ctx = RenderContext(doc)
        cfg = Configuration(
            background_policy=BackgroundPolicy.WHITE,
            color_policy=ColorPolicy.BLACK,
            lineweight_scaling=1.0,
            min_lineweight=0.25,
        )
        out = MatplotlibBackend(ax)
        Frontend(ctx, out, config=cfg).draw_layout(msp, finalize=True)
        pad = max(w_mm, h_mm) * 0.02
        ax.set_xlim(float(ext.extmin.x) - pad, float(ext.extmax.x) + pad)
        ax.set_ylim(float(ext.extmin.y) - pad, float(ext.extmax.y) + pad)
        ax.set_aspect("equal")
        tmp = str(pdf_path) + ".tmp"
        fig.savefig(tmp, format="pdf", facecolor="white")
        plt.close(fig)
        fig = None
        os.replace(tmp, str(pdf_path))
        return True
    except Exception:  # noqa: BLE001
        if fig is not None:
            try:
                import matplotlib.pyplot as plt
                plt.close(fig)
            except Exception:  # noqa: BLE001
                pass
        return False


def ensure_drawing_pdf(pid: str, version: int, p, v: Version) -> Path | None:
    """把工程图 DXF 用 ezdxf + matplotlib 渲染为矢量 PDF（缓存 drawing.pdf）。"""
    d = version_dir(pid, version)
    dxf_path = ensure_drawing_dxf(pid, version, p, v)
    if dxf_path is None:
        return None
    cache = d / "drawing.pdf"
    try:
        if cache.is_file() and cache.stat().st_mtime >= dxf_path.stat().st_mtime and cache.stat().st_size > 500:
            return cache
    except OSError:
        pass
    if dxf_to_pdf(dxf_path, cache) and cache.is_file():
        return cache
    return None


def ensure_drawing_svg(pid: str, version: int, p, v: Version) -> Path | None:
    """渲染 2D 工程图 SVG（带缓存）。"""
    d = version_dir(pid, version)
    proj_path = d / "drawing.json"
    if not proj_path.is_file():
        return None
    cache = d / "drawing.svg"
    try:
        if (cache.is_file() and cache.stat().st_mtime >= proj_path.stat().st_mtime and cache.stat().st_size > 100
                and stamp_matches(cache, p.name)):
            return cache
    except OSError:
        pass
    try:
        from .categories import get_category
        from .drawing import render_drawing_svg
        proj = json.loads(proj_path.read_text(encoding="utf-8"))
        meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
        spec = load_json(v.spec, None) or load_json(p.spec, None) or {}
        cat = get_category(p.category)
        doc_no = "CF-%s-V%d" % (p.id[:6].upper(), v.version)
        svg, _name = render_drawing_svg(proj, meta, spec=spec, product=p.name,
                                        doc_no=doc_no, category_name=cat["name"], sheet_pill="AI 生成 · 尺寸以模型为准")
        cache.write_text(svg, encoding="utf-8")
        write_stamp(cache, p.name)
        return cache
    except Exception:  # noqa: BLE001
        return None


# ─────────────────────────── 3MF ───────────────────────────

def ensure_3mf(pid: str, version: int) -> Path | None:
    d = version_dir(pid, version)
    stl = d / "model.stl"
    if not stl.is_file():
        return None
    out = d / "model.3mf"
    try:
        if out.is_file() and out.stat().st_mtime >= stl.stat().st_mtime and out.stat().st_size > 100:
            return out
    except OSError:
        pass
    try:
        ok = threemf.stl_to_3mf(str(stl), str(out), title="Owl-cad")
        return out if ok else None
    except Exception:  # noqa: BLE001
        return None


# ─────────────────────────── BOM CSV ───────────────────────────

_KIND_ZH = {"hole": "通孔" if True else "孔", "boss": "凸台", "shaft": "轴/柱", "cyl": "圆柱"}
_KIND_ZH2 = {"hole": "孔", "boss": "凸台", "shaft": "轴/柱", "cyl": "圆柱"}


def bom_rows(meta: dict, material_key: str | None = None, category: str = "") -> list[dict]:
    meta = meta or {}
    cat = get_category(category or "general")
    mat = materials.pick_material(material_key, category)
    rows: list[dict] = []
    vol = float(meta.get("volume") or 0)
    bbox = meta.get("bbox") or [0, 0, 0]
    mass = vol / 1000.0 * mat["density"]
    rows.append({
        "no": 1, "type": "主体", "spec": "%s · %s×%s×%s" % (cat["name"], bbox[0], bbox[1], bbox[2]),
        "qty": 1, "material": mat["name"], "unit_g": round(mass, 2), "total_g": round(mass, 2),
        "note": "表面处理：按图纸/样品", "kind": "body",
    })
    groups: dict[tuple, int] = {}
    for c in (meta.get("cyl") or []):
        try:
            d = round(float(c.get("d") or 0), 2)
            ln = round(float(c.get("len") or 0), 1)
            kind = str(c.get("kind") or "cyl")
            through = bool(c.get("through"))
        except (TypeError, ValueError):
            continue
        if d <= 0:
            continue
        # 孔按 (直径, 通/盲, 长度近似区) 分组；轴/凸台按 (直径, 长度)
        if kind == "hole":
            key = (kind, d, "通" if through else "盲", None)
            label_len = ""
        else:
            key = (kind, d, "", ln)
            label_len = "×%.1f" % ln
        groups[key] = groups.get(key, 0) + 1
    idx = 1
    for key, n in sorted(groups.items(), key=lambda kv: (-kv[0][1], kv[1])):
        kind, d, thru, ln = key
        zh = _KIND_ZH2.get(kind, "圆柱")
        spec = "Ø%.2f%s" % (d, (" " + thru) if thru else "")
        if kind == "hole":
            note = ("贯穿" if thru else "盲孔") + " · 按图纸加工"
            typ = "孔（%s）" % zh
        else:
            spec = "Ø%.2f × %.1f" % (d, ln or 0)
            note = "圆柱特征"
            typ = zh
        idx += 1
        rows.append({
            "no": idx, "type": typ, "spec": spec, "qty": n, "material": mat["name"],
            "unit_g": "", "total_g": "", "note": note, "kind": kind,
        })
    return rows


def build_bom_csv(meta: dict, p, material_key: str | None = None) -> str:
    rows = bom_rows(meta, material_key, getattr(p, "category", "") or "")
    mat = materials.pick_material(material_key, getattr(p, "category", "") or "")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Owl-cad BOM 明细表"])
    w.writerow(["项目", getattr(p, "name", ""), "材料", mat["name"], "密度 g/cm³", mat["density"],
                "体积 cm³", round(float((meta or {}).get("volume") or 0) / 1000.0, 2)])
    w.writerow([])
    w.writerow(["序号", "类型", "规格", "数量", "材料", "单重(g)", "总重(g)", "备注"])
    for r in rows:
        w.writerow([r["no"], r["type"], r["spec"], r["qty"], r["material"], r["unit_g"], r["total_g"], r["note"]])
    return "\ufeff" + buf.getvalue()


# ─────────────────────────── 报价单 CSV / PDF ───────────────────────────

_CJK_FONTS = ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
              "Microsoft YaHei", "SimHei", "PingFang SC", "AR PL UMing CN"]


def _local_stl_info(pid: str, version: int) -> dict | None:
    stl = version_dir(pid, version) / "model.stl"
    try:
        if not stl.is_file() or stl.stat().st_size > 80 * 1024 * 1024:
            return None
        return materials._stl_overhang(str(stl))
    except Exception:  # noqa: BLE001
        return None


def _quote_est(meta: dict, category: str, material_key, process_key, infill, batch, stl_info) -> dict:
    return materials.estimate(meta, material_key, process_key, category, infill, batch, stl_info)


def _doc_no(p, v: Version) -> str:
    return "CF-QT-%s-V%d" % (getattr(p, "id", "")[:6].upper(), v.version)


def build_quote_csv(meta: dict, p, v: Version, material_key: str | None = None, process_key: str | None = None,
                    infill: int = 25, batch: int = 1000, stl_info: dict | None = None) -> str:
    meta = meta or {}
    cat = get_category(getattr(p, "category", "") or "general")
    est = _quote_est(meta, getattr(p, "category", ""), material_key, process_key, infill, batch, stl_info)
    mat, proc, cost, extra = est["material"], est["process"], est["cost"], est["extra"]
    bb = meta.get("bbox") or [0, 0, 0]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Owl-cad 报价单"])
    w.writerow(["单号", _doc_no(p, v), "日期", now])
    w.writerow(["项目", getattr(p, "name", ""), "类别", cat["name"]])
    w.writerow(["版本", "v%d" % v.version, "外形尺寸(mm)", "%s × %s × %s" % (bb[0], bb[1], bb[2])])
    w.writerow(["体积(cm³)", est["volume_cm3"], "实体质量(g)", est["solid_mass_g"]])
    w.writerow([])
    w.writerow(["材料", mat["name"], "材料单价(元/kg)", mat["price"], "密度(g/cm³)", mat["density"]])
    w.writerow(["工艺", proc["name"], "填充率(%)", est["infill"] if proc["key"] in ("fdm", "sla") else "", "批量(件)", batch])
    w.writerow([])
    w.writerow(["费用项", "金额(元)"])
    w.writerow(["材料费", cost.get("material", 0)])
    w.writerow(["加工费", cost.get("process", 0)])
    if proc["key"] == "injection":
        w.writerow(["模具费", cost.get("mold", 0)])
        w.writerow(["单件成本(含模具分摊)", cost.get("unit", cost.get("total", 0))])
        w.writerow(["批量总价(%d 件)" % batch, cost.get("total_batch", 0)])
    elif proc["key"] in ("fdm", "sla"):
        w.writerow(["单件耗材(g)", extra.get("filament_g", est["mass_g"])])
        w.writerow(["单件报价(元)", cost.get("total", 0)])
        w.writerow(["%d 件合计(元)" % batch, round(float(cost.get("total", 0)) * batch, 2)])
    else:
        w.writerow(["单件报价(元)", cost.get("total", 0)])
        w.writerow(["%d 件合计(元)" % batch, round(float(cost.get("total", 0)) * batch, 2)])
    w.writerow(["预计工时(min)", est["time_min"]])
    w.writerow([])
    for n in est.get("notes") or []:
        w.writerow(["说明", n])
    w.writerow(["免责声明", est.get("disclaimer", "")])
    return "\ufeff" + buf.getvalue()


def _cjk_ok() -> bool:
    try:
        from matplotlib import font_manager

        names = {f.name for f in font_manager.fontManager.ttflist}
        return any(n in names for n in _CJK_FONTS)
    except Exception:  # noqa: BLE001
        return False


def ensure_quote_pdf(pid: str, version: int, p, v: Version, material_key: str | None = None,
                     process_key: str | None = None, infill: int = 25, batch: int = 1000) -> Path | None:
    """生成单页报价单 PDF（matplotlib 矢量文字，按参数缓存）。"""
    d = version_dir(pid, version)
    stl = d / "model.stl"
    if not stl.is_file():
        return None
    infill = int(min(max(int(infill or 25), 5), 100))
    batch = int(min(max(int(batch or 1000), 1), 1000000))
    mk = material_key or "auto"
    pk = process_key or "auto"
    cache = d / ("quote_%s_%s_%d_%d.pdf" % (str(mk)[:16], str(pk)[:16], infill, batch))
    try:
        if cache.is_file() and cache.stat().st_mtime >= stl.stat().st_mtime and cache.stat().st_size > 500:
            return cache
    except OSError:
        pass
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt

        cjk = _cjk_ok()
        plt.rcParams["font.sans-serif"] = _CJK_FONTS + ["DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
        cat = get_category(getattr(p, "category", "") or "general")
        stl_info = _local_stl_info(pid, version)
        est = _quote_est(meta, getattr(p, "category", ""), material_key, process_key, infill, batch, stl_info)
        mat, proc, cost, extra = est["material"], est["process"], est["cost"], est["extra"]
        bb = meta.get("bbox") or [0, 0, 0]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        def L(zh: str, en: str) -> str:
            return zh if cjk else en

        fig = plt.figure(figsize=(8.27, 11.69), dpi=150)
        fig.patch.set_facecolor("white")
        fig.text(0.07, 0.945, L("Owl-cad 报价单", "Owl-cad Quotation"), fontsize=22, fontweight="bold", color="#111")
        fig.text(0.07, 0.922, L("单号 %s  ·  %s", "No. %s  ·  %s") % (_doc_no(p, v), now), fontsize=9.5, color="#666")
        fig.text(0.93, 0.945, "OWL-CAD", fontsize=11, fontweight="bold", color="#2563eb", ha="right")
        fig.add_artist(plt.Line2D([0.07, 0.93], [0.905, 0.905], color="#2563eb", lw=1.6))

        y = 0.875
        rows1 = [
            (L("项目名称", "Project"), str(getattr(p, "name", ""))),
            (L("产品类别", "Category"), cat["name"] if cjk else str(cat.get("key", ""))),
            (L("版本号", "Version"), "v%d" % v.version),
            (L("外形尺寸", "Bounding box"), "%s × %s × %s mm" % (bb[0], bb[1], bb[2])),
            (L("体积 / 实体质量", "Volume / Solid mass"), "%.2f cm³ / %.1f g" % (est["volume_cm3"], est["solid_mass_g"])),
        ]
        mat_name = mat["name"] if cjk else mat["key"].upper()
        proc_name = proc["name"] if cjk else proc["key"].upper()
        rows2 = [
            (L("选用材料", "Material"), "%s  (%s %s/kg, %s g/cm³)" % (mat_name, _fmt_price(mat["price"]), L("元", "CNY"), mat["density"])),
            (L("制造工艺", "Process"), proc_name),
            (L("填充率 / 批量", "Infill / Batch"), "%s / %s" % (("%d%%" % infill) if proc["key"] in ("fdm", "sla") else "-", batch)),
            (L("预计工时", "Est. time"), "%.1f min" % est["time_min"]),
        ]

        def draw_rows(rows, y0):
            yy = y0
            for k, val in rows:
                fig.text(0.075, yy, k, fontsize=9.5, color="#666")
                fig.text(0.33, yy, val, fontsize=10.5, color="#111")
                yy -= 0.026
            return yy - 0.012

        y = draw_rows(rows1, y)
        y = draw_rows(rows2, y)
        fig.add_artist(plt.Line2D([0.07, 0.93], [y + 0.006, y + 0.006], color="#ddd", lw=0.8))

        # 费用明细表
        if proc["key"] == "injection":
            items = [
                (L("材料费（单件）", "Material (unit)"), cost.get("material", 0)),
                (L("加工费（单件）", "Processing (unit)"), cost.get("process", 0)),
                (L("模具费", "Mold cost"), cost.get("mold", 0)),
                (L("单件成本（含模具分摊）", "Unit cost (incl. mold)"), cost.get("unit", cost.get("total", 0))),
                (L("批量总价（%d 件）", "Batch total (%d pcs)") % batch, cost.get("total_batch", 0)),
            ]
            big = L("单件成本", "Unit cost")
            big_val = cost.get("unit", cost.get("total", 0))
        else:
            items = [
                (L("材料费", "Material"), cost.get("material", 0)),
                (L("加工费", "Processing"), cost.get("process", 0)),
                (L("单件报价", "Unit price"), cost.get("total", 0)),
                (L("批量总价（%d 件）", "Batch total (%d pcs)") % batch, round(float(cost.get("total", 0)) * batch, 2)),
            ]
            big = L("单件报价", "Unit price")
            big_val = cost.get("total", 0)

        y -= 0.03
        fig.text(0.07, y, L("费用明细", "Cost breakdown"), fontsize=12.5, fontweight="bold", color="#111")
        y -= 0.028
        for k, val in items:
            fig.text(0.075, y, k, fontsize=10, color="#333")
            fig.text(0.925, y, L("¥ {:,.2f}", "CNY {:,.2f}").format(float(val or 0)), fontsize=10.5, ha="right", color="#111")
            fig.add_artist(plt.Line2D([0.07, 0.93], [y - 0.006, y - 0.006], color="#eee", lw=0.6))
            y -= 0.027

        y -= 0.008
        fig.text(0.075, y, big, fontsize=11.5, fontweight="bold", color="#111")
        fig.text(0.925, y, L("¥ {:,.2f}", "CNY {:,.2f}").format(float(big_val or 0)), fontsize=17, fontweight="bold", ha="right", color="#2563eb")
        y -= 0.04

        notes = list(est.get("notes") or [])
        if notes:
            fig.text(0.07, y, L("估算说明", "Notes"), fontsize=11, fontweight="bold", color="#111")
            y -= 0.024
            for n in notes[:5]:
                fig.text(0.075, y, "· " + str(n)[:120], fontsize=8.5, color="#555")
                y -= 0.021
        # 签章区
        y = max(y, 0.16)
        fig.add_artist(plt.Line2D([0.07, 0.93], [0.135, 0.135], color="#ddd", lw=0.8))
        fig.text(0.075, 0.115, L("报价人/日期：______________", "Quoted by / Date: ______________"), fontsize=9, color="#555")
        fig.text(0.925, 0.115, L("客户确认：______________", "Customer sign: ______________"), fontsize=9, color="#555", ha="right")
        fig.text(0.075, 0.07, (est.get("disclaimer") or "") if cjk else "Estimate only; actual quotation is subject to formal review.",
                 fontsize=8, color="#888")
        fig.text(0.075, 0.045, "Generated by Owl-cad", fontsize=7.5, color="#aaa")

        tmp = str(cache) + ".tmp"
        fig.savefig(tmp, format="pdf", facecolor="white")
        plt.close(fig)
        os.replace(tmp, str(cache))
        return cache
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("cadforge.exports").exception("报价单 PDF 生成失败")
        return None


def _fmt_price(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "0"
    return ("%.0f" % f) if abs(f - round(f)) < 1e-9 else ("%.2f" % f)


# ─────────────────────────── 一键打包 ZIP ───────────────────────────

def _readme_text(p, v: Version, meta: dict, material_key: str | None = None, files: list[str] | None = None) -> str:
    cat = get_category(p.category)
    mat = materials.pick_material(material_key, p.category)
    est = materials.estimate(meta, material_key, None, p.category)
    bb = meta.get("bbox") or [0, 0, 0]
    lines = [
        "Owl-cad 导出包",
        "================",
        "项目名称: %s" % p.name,
        "产品类别: %s" % cat["name"],
        "版本: v%d" % v.version,
        "生成时间: %s" % datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "外形尺寸: %s × %s × %s mm" % (bb[0], bb[1], bb[2]),
        "体积: %.2f cm³" % (float(meta.get("volume") or 0) / 1000.0),
        "推荐材料: %s（密度 %.2f g/cm³）" % (mat["name"], mat["density"]),
        "估算质量: %.1f g" % est["solid_mass_g"],
        "",
        "文件说明:",
        "  model.stl          3D 打印网格（mm）",
        "  model.step         STEP AP214 实体（可编辑 CAD）",
        "  model.3mf          3MF 打印格式",
        "  drawing.dxf        2D 工程图 DXF（R2010，真实尺寸标注，可另存为 DWG）",
        "  drawing.pdf        2D 工程图 PDF（打印/预览）",
        "  drawing.svg        2D 工程图矢量预览",
        "  flat.dxf / flat.svg  钣金展开图（若有）",
        "  bom.csv            BOM 明细表",
        "  quote.pdf / quote.csv  成本估算报价单（按默认工艺，可在网页按材料/工艺重新导出）",
        "  meta.json          几何元数据",
        "  model.py           建模脚本（build123d，可再次运行修改）",
        "",
        "说明: 尺寸以 3D 模型为准；实际加工请结合工艺公差与表面处理要求。",
    ]
    return "\n".join(lines) + "\n"


def build_package_zip(pid: str, version: int, p, v: Version, material_key: str | None = None,
                      process_key: str | None = None, infill: int = 25, batch: int = 1000) -> Path | None:
    d = version_dir(pid, version)
    stl = d / "model.stl"
    if not stl.is_file():
        return None
    dxf = ensure_drawing_dxf(pid, version, p, v)
    pdf = ensure_drawing_pdf(pid, version, p, v)
    svg = ensure_drawing_svg(pid, version, p, v)
    mf = ensure_3mf(pid, version)
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    qpdf = ensure_quote_pdf(pid, version, p, v, material_key, process_key, infill, batch)
    qcsv = build_quote_csv(meta, p, v, material_key, process_key, infill, batch, _local_stl_info(pid, version))
    out = d / "package.zip"
    tmp = str(out) + ".tmp"
    names = {
        "model.stl": "model.stl", "model.step": "model.step", "model.3mf": "model.3mf",
        "flat.dxf": "flat.dxf", "flat.svg": "flat.svg", "drawing.json": "drawing.json",
        "drawing.dxf": "drawing.dxf", "drawing.pdf": "drawing.pdf", "drawing.svg": "drawing.svg",
        "model.py": "model.py",
    }
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, arc in names.items():
            fp = d / src
            if src == "drawing.dxf" and dxf is not None:
                fp = dxf
            elif src == "drawing.pdf" and pdf is not None:
                fp = pdf
            elif src == "drawing.svg" and svg is not None:
                fp = svg
            elif src == "model.3mf" and mf is not None:
                fp = mf
            elif src == "model.py":
                if v.code:
                    z.writestr("model.py", v.code)
                continue
            if fp.is_file():
                z.write(str(fp), arc)
        z.writestr("bom.csv", build_bom_csv(meta, p, material_key))
        z.writestr("quote.csv", qcsv)
        if qpdf is not None and qpdf.is_file():
            z.write(str(qpdf), "quote.pdf")
        z.writestr("meta.json", json.dumps({"project": p.name, "category": p.category, "version": version,
                                            "meta": meta}, ensure_ascii=False, indent=2))
        z.writestr("README.txt", _readme_text(p, v, meta, material_key))
    os.replace(tmp, str(out))
    return out


# ─────────────────────────── 项目备份 / 恢复 ───────────────────────────

def export_project_json(db, p) -> dict:
    versions = db.query(Version).filter(Version.project_id == p.id).order_by(Version.version.asc()).all()
    return {
        "format": "cadforge-project",
        "format_version": 1,
        "name": p.name,
        "category": p.category,
        "description": p.description or "",
        "code": p.code or "",
        "meta": load_json(p.meta, {}),
        "spec": load_json(p.spec, {}),
        "template_id": p.template_id or "",
        "template_params": load_json(p.template_params, {}),
        "current_version": p.current_version or 0,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "history": [
            {"version": v.version, "note": v.note or "", "source": v.source or "chat",
             "code": v.code or "", "spec": load_json(v.spec, {}), "meta": load_json(v.meta, {})}
            for v in versions
        ],
    }
