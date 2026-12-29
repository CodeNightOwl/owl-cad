# -*- coding: utf-8 -*-
"""模型与图纸文件下载：STL / STEP / 展开图 DXF·SVG / 投影数据 / 2D 工程图 SVG。"""
import json
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from ..categories import get_category
from ..database import get_db
from ..drawing import render_drawing_svg
from ..drawing_dxf import render_drawing_dxf
from .. import exports, mesh_formats
from ..models import Concept, Project, User, Version
from ..security import get_current_user
from ..service import concept_dir, get_owned, load_json, version_dir

router = APIRouter(prefix="/api/projects", tags=["files"])

_MEDIA = {
    "stl": "model/stl",
    "step": "application/step",
    "dxf": "application/dxf",
    "svg": "image/svg+xml",
    "3mf": "model/3mf",
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "zip": "application/zip",
}


def _safe_name(name: str, fallback: str) -> str:
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", (name or "").strip())
    s = s.strip(". ")[:60]
    return s or fallback


def _get_version(db, pid, version) -> Version:
    v = db.query(Version).filter(Version.project_id == pid, Version.version == version).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    return v


def _file_response(path, media_type, ascii_name, download, dl_name):
    if not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    if download:
        return FileResponse(str(path), media_type=media_type, filename=dl_name)
    return FileResponse(str(path), media_type=media_type,
                        headers={"Content-Disposition": 'inline; filename="%s"' % ascii_name,
                                 "Cache-Control": "private, max-age=0, must-revalidate"})


@router.get("/{pid}/versions/{version}/model.stl")
def get_stl(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    base = _safe_name(p.name, "model")
    return _file_response(version_dir(pid, version) / "model.stl", _MEDIA["stl"], "model-v%d.stl" % version,
                          download, "%s-v%d.stl" % (base, version))


@router.get("/{pid}/versions/{version}/model.step")
def get_step(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    base = _safe_name(p.name, "model")
    return _file_response(version_dir(pid, version) / "model.step", _MEDIA["step"], "model-v%d.step" % version,
                          download, "%s-v%d.step" % (base, version))


@router.get("/{pid}/versions/{version}/flat.dxf")
def get_dxf(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    base = _safe_name(p.name, "flat")
    return _file_response(version_dir(pid, version) / "flat.dxf", _MEDIA["dxf"], "flat-v%d.dxf" % version,
                          download, "%s-展开图-v%d.dxf" % (base, version))


@router.get("/{pid}/versions/{version}/flat.svg")
def get_flat_svg(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    base = _safe_name(p.name, "flat")
    return _file_response(version_dir(pid, version) / "flat.svg", _MEDIA["svg"], "flat-v%d.svg" % version,
                          download, "%s-展开图-v%d.svg" % (base, version))


@router.get("/{pid}/versions/{version}/drawing.json")
def get_drawing_json(pid: str, version: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, user, pid)
    _get_version(db, pid, version)
    path = version_dir(pid, version) / "drawing.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="该模型没有投影数据")
    return JSONResponse(load_json(path.read_text(encoding="utf-8"), {}))


@router.get("/{pid}/versions/{version}/drawing.svg")
def get_drawing_svg(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    d = version_dir(pid, version)
    proj_path = d / "drawing.json"
    if not proj_path.is_file():
        raise HTTPException(status_code=500, detail="渲染工程图失败：该模型没有投影数据")
    cache = d / "drawing.svg"
    need = True
    if cache.is_file():
        try:
            need = (cache.stat().st_mtime < proj_path.stat().st_mtime
                    or not exports.stamp_matches(cache, p.name))
        except OSError:
            need = True
    base = _safe_name(p.name, "drawing")
    if download:
        if need:
            svg = _render(p, v, proj_path)
            try:
                cache.write_text(svg, encoding="utf-8")
                exports.write_stamp(cache, p.name)
            except OSError:
                pass
        return _file_response(cache, _MEDIA["svg"], "drawing-v%d.svg" % version, True,
                              "%s-工程图-v%d.svg" % (base, version))
    if need:
        svg = _render(p, v, proj_path)
        try:
            cache.write_text(svg, encoding="utf-8")
            exports.write_stamp(cache, p.name)
        except OSError:
            pass
    path = cache if cache.is_file() else None
    if path is None:
        return Response(content=_render(p, v, proj_path), media_type=_MEDIA["svg"])
    return _file_response(path, _MEDIA["svg"], "drawing-v%d.svg" % version, False, "")


@router.get("/{pid}/versions/{version}/drawing.dxf")
def get_drawing_dxf(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """2D 工程图 DXF（R2010，mm，1:1，真实 DIMENSION 标注，按需生成并缓存）。"""
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    d = version_dir(pid, version)
    proj_path = d / "drawing.json"
    if not proj_path.is_file():
        raise HTTPException(status_code=404, detail="该模型没有投影数据")
    cache = d / "drawing.dxf"
    need = True
    if cache.is_file():
        try:
            need = (cache.stat().st_mtime < proj_path.stat().st_mtime
                    or not exports.stamp_matches(cache, p.name))
        except OSError:
            need = True
    base = _safe_name(p.name, "drawing")
    content = None
    if need:
        content = _render_dxf(p, v, proj_path)
        try:
            cache.write_text(content, encoding="utf-8")
            exports.write_stamp(cache, p.name)
        except OSError:
            pass
    if cache.is_file():
        return _file_response(cache, _MEDIA["dxf"], "drawing-v%d.dxf" % version, download,
                              "%s-工程图-v%d.dxf" % (base, version))
    if content is None:
        content = _render_dxf(p, v, proj_path)
    disp = "attachment" if download else "inline"
    return Response(content=content.encode("utf-8"), media_type=_MEDIA["dxf"],
                    headers={"Content-Disposition": '%s; filename="drawing-v%d.dxf"' % (disp, version),
                             "Cache-Control": "private, max-age=0, must-revalidate"})


def _render(p, v: Version, proj_path) -> str:
    proj = load_json(proj_path.read_text(encoding="utf-8"), {})
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    spec = load_json(v.spec, None) or load_json(p.spec, None) or {}
    cat = get_category(p.category)
    doc_no = "CF-%s-V%d" % (p.id[:6].upper(), v.version)
    svg, _name = render_drawing_svg(proj, meta, spec=spec, product=p.name,
                                    doc_no=doc_no, category_name=cat["name"], sheet_pill="AI 生成 · 尺寸以模型为准")
    return svg


def _render_dxf(p, v: Version, proj_path) -> str:
    proj = load_json(proj_path.read_text(encoding="utf-8"), {})
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    spec = load_json(v.spec, None) or load_json(p.spec, None) or {}
    cat = get_category(p.category)
    doc_no = "CF-%s-V%d" % (p.id[:6].upper(), v.version)
    return render_drawing_dxf(proj, meta, spec=spec, product=p.name,
                              doc_no=doc_no, category_name=cat["name"])


@router.get("/{pid}/versions/{version}/model.3mf")
def get_3mf(pid: str, version: int, download: bool = Query(False), colored: bool = Query(False),
            color: str | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """3MF 打印格式（由 STL 按需转换并缓存）；colored=1 时可带材质颜色。"""
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    base = _safe_name(p.name, "model")
    if colored:
        stl = version_dir(pid, version) / "model.stl"
        if stl.is_file():
            col = color or mesh_formats.DEFAULT_COLOR
            hx = mesh_formats.color_hex(col).lstrip("#")
            cache = version_dir(pid, version) / ("model-colored-%s.3mf" % hx)
            need = (not cache.is_file()) or cache.stat().st_mtime < stl.stat().st_mtime
            if need:
                ok = False
                try:
                    ok = mesh_formats.stl_to_3mf_colored(str(stl), str(cache), col, p.name)
                except Exception:  # noqa: BLE001
                    ok = False
                if not ok:
                    cache = None
            if cache is not None and cache.is_file():
                return _file_response(cache, _MEDIA["3mf"], "model-v%d-color.3mf" % version, download,
                                      "%s-v%d-彩色.3mf" % (base, version))
    path = exports.ensure_3mf(pid, version)
    if path is None:
        raise HTTPException(status_code=404, detail="模型不存在或转换失败")
    return _file_response(path, _MEDIA["3mf"], "model-v%d.3mf" % version, download, "%s-v%d.3mf" % (base, version))


def _disp(filename: str, ascii_name: str, download: bool) -> dict:
    kind = "attachment" if download else "inline"
    return {"Content-Disposition": "%s; filename=\"%s\"; filename*=UTF-8''%s" % (kind, ascii_name, quote(filename, safe="")),
            "Cache-Control": "private, max-age=0, must-revalidate"}


def _tris_for(p: Project, version: int):
    stl = version_dir(p.id, version) / "model.stl"
    if not stl.is_file():
        raise HTTPException(status_code=404, detail="模型不存在")
    if stl.stat().st_size > 80 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="STL 文件过大（>80MB）")
    return mesh_formats.read_tris(str(stl))


@router.get("/{pid}/versions/{version}/model.glb")
def get_glb(pid: str, version: int, download: bool = Query(False), color: str | None = Query(None),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """GLB 通用三维格式（也可用于 Web / AR 查看）。"""
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    tris = _tris_for(p, version)
    data = mesh_formats.export_glb(tris, color or mesh_formats.DEFAULT_COLOR)
    base = _safe_name(p.name, "model")
    return Response(content=data, media_type="model/gltf-binary",
                    headers=_disp("%s-v%d.glb" % (base, version), "model-v%d.glb" % version, download))


@router.get("/{pid}/versions/{version}/model.gltf")
def get_gltf(pid: str, version: int, download: bool = Query(False), color: str | None = Query(None),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """glTF (JSON，内嵌 base64 缓冲)。"""
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    tris = _tris_for(p, version)
    text = mesh_formats.export_gltf(tris, color or mesh_formats.DEFAULT_COLOR)
    base = _safe_name(p.name, "model")
    return Response(content=text.encode("utf-8"), media_type="model/gltf+json",
                    headers=_disp("%s-v%d.gltf" % (base, version), "model-v%d.gltf" % version, download))


@router.get("/{pid}/versions/{version}/model.usdz")
def get_usdz(pid: str, version: int, download: bool = Query(False), color: str | None = Query(None),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """USDZ（iOS AR Quick Look 可直接预览）。"""
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    tris = _tris_for(p, version)
    data = mesh_formats.export_usdz(tris, color or mesh_formats.DEFAULT_COLOR, _safe_name(p.name, "model"))
    base = _safe_name(p.name, "model")
    return Response(content=data, media_type="model/vnd.usdz+zip",
                    headers=_disp("%s-v%d.usdz" % (base, version), "model-v%d.usdz" % version, download))


@router.get("/{pid}/versions/{version}/model.obj")
def get_obj(pid: str, version: int, download: bool = Query(False), color: str | None = Query(None),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Wavefront OBJ + MTL（Blender / KeyShot 等通用）。"""
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    tris = _tris_for(p, version)
    obj, _mtl = mesh_formats.export_obj(tris, color or mesh_formats.DEFAULT_COLOR, "model")
    base = _safe_name(p.name, "model")
    return Response(content=obj.encode("utf-8"), media_type="model/obj",
                    headers=_disp("%s-v%d.obj" % (base, version), "model-v%d.obj" % version, download))


@router.get("/{pid}/versions/{version}/model.mtl")
def get_mtl(pid: str, version: int, color: str | None = Query(None),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    _get_version(db, pid, version)
    tris = _tris_for(p, version)
    _obj, mtl = mesh_formats.export_obj(tris, color or mesh_formats.DEFAULT_COLOR, "model")
    return Response(content=mtl.encode("utf-8"), media_type="model/mtl",
                    headers={"Cache-Control": "private, max-age=0, must-revalidate"})


@router.get("/{pid}/versions/{version}/drawing.pdf")
def get_drawing_pdf(pid: str, version: int, download: bool = Query(False), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """2D 工程图 PDF（由工程图 DXF 矢量渲染并缓存）。"""
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    path = exports.ensure_drawing_pdf(pid, version, p, v)
    if path is None:
        raise HTTPException(status_code=500, detail="生成 PDF 失败：该模型没有投影数据或渲染器不可用")
    base = _safe_name(p.name, "drawing")
    return _file_response(path, _MEDIA["pdf"], "drawing-v%d.pdf" % version, download, "%s-工程图-v%d.pdf" % (base, version))


@router.get("/{pid}/versions/{version}/bom.csv")
def get_bom(pid: str, version: int, download: bool = Query(True), material: str | None = Query(None),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    text = exports.build_bom_csv(meta, p, material)
    base = _safe_name(p.name, "bom")
    disp = "attachment" if download else "inline"
    fn = _url_quote("%s-BOM-v%d.csv" % (base, version))
    return Response(content=text.encode("utf-8"), media_type=_MEDIA["csv"],
                    headers={"Content-Disposition": "%s; filename*=UTF-8''%s" % (disp, fn),
                             "Cache-Control": "private, max-age=0, must-revalidate"})


def _url_quote(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")


@router.get("/{pid}/versions/{version}/quote.csv")
def get_quote_csv(pid: str, version: int, download: bool = Query(True), material: str | None = Query(None),
                  process: str | None = Query(None), infill: int = Query(25, ge=5, le=100),
                  batch: int = Query(1000, ge=1, le=1000000),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """按材料/工艺/批量导出的成本估算报价单（CSV）。"""
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    if not (version_dir(pid, version) / "model.stl").is_file():
        raise HTTPException(status_code=404, detail="模型不存在")
    meta = load_json(v.meta, {}) or load_json(p.meta, {}) or {}
    stl_info = exports._local_stl_info(pid, version)
    text = exports.build_quote_csv(meta, p, v, material, process, infill, batch, stl_info)
    base = _safe_name(p.name, "quote")
    disp = "attachment" if download else "inline"
    fn = _url_quote("%s-报价单-v%d.csv" % (base, version))
    return Response(content=text.encode("utf-8"), media_type=_MEDIA["csv"],
                    headers={"Content-Disposition": "%s; filename*=UTF-8''%s" % (disp, fn),
                             "Cache-Control": "private, max-age=0, must-revalidate"})


@router.get("/{pid}/versions/{version}/quote.pdf")
def get_quote_pdf(pid: str, version: int, download: bool = Query(True), material: str | None = Query(None),
                  process: str | None = Query(None), infill: int = Query(25, ge=5, le=100),
                  batch: int = Query(1000, ge=1, le=1000000),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """按材料/工艺/批量导出的成本估算报价单（PDF，按参数缓存）。"""
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    path = exports.ensure_quote_pdf(pid, version, p, v, material, process, infill, batch)
    if path is None:
        raise HTTPException(status_code=500, detail="生成报价单失败：模型不存在或渲染器不可用")
    base = _safe_name(p.name, "quote")
    return _file_response(path, _MEDIA["pdf"], "quote-v%d.pdf" % version, download,
                          "%s-报价单-v%d.pdf" % (base, version))


@router.get("/{pid}/versions/{version}/package.zip")
def get_package(pid: str, version: int, material: str | None = Query(None), process: str | None = Query(None),
                infill: int = Query(25, ge=5, le=100), batch: int = Query(1000, ge=1, le=1000000),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """一键打包：STL/STEP/3MF/工程图 DXF·PDF·SVG/展开图/BOM/报价单/README/脚本。"""
    p = get_owned(db, user, pid)
    v = _get_version(db, pid, version)
    path = exports.build_package_zip(pid, version, p, v, material, process, infill, batch)
    if path is None:
        raise HTTPException(status_code=404, detail="模型不存在")
    base = _safe_name(p.name, "package")
    return FileResponse(str(path), media_type=_MEDIA["zip"], filename="%s-v%d.zip" % (base, version))


@router.get("/{pid}/concepts/{cid}/model.stl")
def get_concept_stl(pid: str, cid: int, download: bool = Query(False), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    p = get_owned(db, user, pid)
    c = db.get(Concept, cid)
    if c is None or c.project_id != pid:
        raise HTTPException(status_code=404, detail="外观方案不存在")
    base = _safe_name(p.name, "concept")
    return _file_response(concept_dir(pid, c.uid) / "model.stl", _MEDIA["stl"], "concept-%d.stl" % c.id,
                          download, "%s-外观方案-%d.stl" % (base, c.id))
