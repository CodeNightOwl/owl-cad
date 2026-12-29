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

def _render_dxf(p, v: Version, proj_path: Path) -> str:
    from .drawing_dxf import render_drawing_dxf

    proj = load_json(proj_path.read_text(encoding="utf-8"), {})
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    spec = load_json(v.spec, None) or load_json(p.spec, None) or {}
    cat = get_category(p.category)
    doc_no = "CF-%s-V%d" % (p.id[:6].upper(), v.version)
    return render_drawing_dxf(proj, meta, spec=spec, product=spec.get("product") or p.name,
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
            need = cache.stat().st_mtime < proj_path.stat().st_mtime
        except OSError:
            need = True
    if need:
        content = _render_dxf(p, v, proj_path)
        try:
            cache.write_text(content, encoding="utf-8")
        except OSError:
            pass
    return cache if cache.is_file() else None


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
        msp = doc.modelspace()
        ext = ezbbox.extents(msp)
        if not ext.has_data:
            return None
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
        tmp = str(cache) + ".tmp"
        fig.savefig(tmp, format="pdf", facecolor="white")
        plt.close(fig)
        os.replace(tmp, str(cache))
        return cache
    except Exception:  # noqa: BLE001
        return None


def ensure_drawing_svg(pid: str, version: int, p, v: Version) -> Path | None:
    """渲染 2D 工程图 SVG（带缓存）。"""
    d = version_dir(pid, version)
    proj_path = d / "drawing.json"
    if not proj_path.is_file():
        return None
    cache = d / "drawing.svg"
    try:
        if cache.is_file() and cache.stat().st_mtime >= proj_path.stat().st_mtime and cache.stat().st_size > 100:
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
        svg, _name = render_drawing_svg(proj, meta, spec=spec, product=spec.get("product") or p.name,
                                        doc_no=doc_no, category_name=cat["name"], sheet_pill="AI 生成 · 尺寸以模型为准")
        cache.write_text(svg, encoding="utf-8")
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
        "  meta.json          几何元数据",
        "  model.py           建模脚本（build123d，可再次运行修改）",
        "",
        "说明: 尺寸以 3D 模型为准；实际加工请结合工艺公差与表面处理要求。",
    ]
    return "\n".join(lines) + "\n"


def build_package_zip(pid: str, version: int, p, v: Version, material_key: str | None = None) -> Path | None:
    d = version_dir(pid, version)
    stl = d / "model.stl"
    if not stl.is_file():
        return None
    dxf = ensure_drawing_dxf(pid, version, p, v)
    pdf = ensure_drawing_pdf(pid, version, p, v)
    svg = ensure_drawing_svg(pid, version, p, v)
    mf = ensure_3mf(pid, version)
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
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
