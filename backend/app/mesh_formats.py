# -*- coding: utf-8 -*-
"""通用网格格式导出（glTF / GLB / OBJ+MTL / USDZ / 彩色 3MF）与轻量 GIF 动画渲染（转台 / 爆炸）。"""
from __future__ import annotations

import base64
import io
import json
import math
import os
import struct
import zipfile

import numpy as np

from . import mesh_adv

DEFAULT_COLOR = "#5b8def"


def parse_color(color) -> tuple[float, float, float, float]:
    """支持 '#RRGGBB'、'#RRGGBBAA'、[r,g,b] (0-255 或 0-1)、命名色。"""
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        vals = [float(x) for x in color[:4]]
        if max(vals) > 1.0:
            vals = [v / 255.0 for v in vals]
        if len(vals) == 3:
            vals.append(1.0)
        return tuple(max(0.0, min(1.0, v)) for v in vals)  # type: ignore[return-value]
    s = str(color or DEFAULT_COLOR).strip()
    named = {"red": "#e5484d", "blue": "#5b8def", "green": "#30a46c", "gray": "#8b8d98", "grey": "#8b8d98",
             "orange": "#f76b15", "yellow": "#f5d90a", "black": "#1c2024", "white": "#ffffff",
             "silver": "#c0c4cc", "gold": "#d4a72c"}
    s = named.get(s.lower(), s)
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        a = int(s[6:8], 16) if len(s) >= 8 else 255
    except ValueError:
        r, g, b, a = 91, 141, 239, 255
    return (r / 255.0, g / 255.0, b / 255.0, a / 255.0)


def color_hex(color) -> str:
    r, g, b, a = parse_color(color)
    return "#%02x%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255), int(a * 255))


def read_tris(path) -> np.ndarray:
    return mesh_adv.read_stl_bytes(open(path, "rb").read())


def _face_normals(tris: np.ndarray) -> np.ndarray:
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    return cr / np.maximum(ln[:, None], 1e-12)


def _flat_streams(tris: np.ndarray):
    """非索引扁平流：每三角 3 顶点位置(float32) + 3 个面法线(float32)。"""
    nrm = _face_normals(tris)
    pos = np.ascontiguousarray(tris.astype("<f4"))
    nor = np.ascontiguousarray(np.repeat(nrm[:, None, :], 3, axis=1).astype("<f4"))
    return pos.reshape(-1, 3), nor.reshape(-1, 3)


# ─────────────────────────────── glTF / GLB ───────────────────────────────

def _gltf_json(tris: np.ndarray, color, buffer_uri: str | None, bin_len: int) -> dict:
    pos, nor = _flat_streams(tris)
    count = int(len(pos))
    r, g, b, a = parse_color(color)
    bmin = pos.min(axis=0).astype(float).tolist()
    bmax = pos.max(axis=0).astype(float).tolist()
    buf = {"byteLength": int(bin_len)}
    if buffer_uri:
        buf["uri"] = buffer_uri
    return {
        "asset": {"version": "2.0", "generator": "Owl-cad"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "model"}],
        "meshes": [{"name": "model", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "material": 0, "mode": 4}]}],
        "materials": [{"name": "material", "doubleSided": True,
                       "pbrMetallicRoughness": {"baseColorFactor": [round(r, 4), round(g, 4), round(b, 4), round(a, 4)],
                                                "metallicFactor": 0.15, "roughnessFactor": 0.55}}],
        "buffers": [buf],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": int(pos.nbytes), "target": 34962},
            {"buffer": 0, "byteOffset": int(pos.nbytes), "byteLength": int(nor.nbytes), "target": 34962},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": count, "type": "VEC3", "min": bmin, "max": bmax},
            {"bufferView": 1, "componentType": 5126, "count": count, "type": "VEC3"},
        ],
    }


def export_glb(tris: np.ndarray, color=DEFAULT_COLOR) -> bytes:
    pos, nor = _flat_streams(tris)
    bin_data = pos.tobytes() + nor.tobytes()
    pad = (4 - len(bin_data) % 4) % 4
    bin_data += b"\x00" * pad
    doc = _gltf_json(tris, color, None, len(bin_data))
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(bin_data)
    out = io.BytesIO()
    out.write(struct.pack("<4sII", b"glTF", 2, total))
    out.write(struct.pack("<I4s", len(js), b"JSON"))
    out.write(js)
    out.write(struct.pack("<I4s", len(bin_data), b"BIN\x00"))
    out.write(bin_data)
    return out.getvalue()


def export_gltf(tris: np.ndarray, color=DEFAULT_COLOR) -> str:
    pos, nor = _flat_streams(tris)
    bin_data = pos.tobytes() + nor.tobytes()
    uri = "data:application/octet-stream;base64," + base64.b64encode(bin_data).decode("ascii")
    doc = _gltf_json(tris, color, uri, len(bin_data))
    return json.dumps(doc, separators=(",", ":"))


# ─────────────────────────────── OBJ + MTL ───────────────────────────────

def export_obj(tris: np.ndarray, color=DEFAULT_COLOR, name: str = "model") -> tuple[str, str]:
    verts, faces = mesh_adv._weld_index(tris)
    nrm = _face_normals(tris)
    r, g, b, _a = parse_color(color)
    lines = ["# Owl-cad OBJ export", "mtllib %s.mtl" % name, "o %s" % name, "usemtl material"]
    lines.extend("v %.4f %.4f %.4f" % (float(x), float(y), float(z)) for x, y, z in verts)
    lines.extend("vn %.5f %.5f %.5f" % (float(x), float(y), float(z)) for x, y, z in nrm)
    for i, (a, b_, c) in enumerate(faces):
        lines.append("f %d//%d %d//%d %d//%d" % (a + 1, i + 1, b_ + 1, i + 1, c + 1, i + 1))
    mtl = "\n".join([
        "newmtl material",
        "Ka 0.2 0.2 0.2",
        "Kd %.4f %.4f %.4f" % (r, g, b),
        "Ks 0.1 0.1 0.1",
        "Ns 40",
        "d 1.0",
        "illum 2",
        "",
    ])
    return "\n".join(lines) + "\n", mtl


# ─────────────────────────────── USDZ ───────────────────────────────

def export_usdz(tris: np.ndarray, color=DEFAULT_COLOR, name: str = "model") -> bytes:
    verts, faces = mesh_adv._weld_index(tris)
    # Z-up(mm) → Y-up(m) 供 AR Quick Look 使用
    v = np.stack([verts[:, 0], verts[:, 2], -verts[:, 1]], axis=1) * 0.001
    r, g, b, _a = parse_color(color)
    counts = ", ".join("3" for _ in range(len(faces)))
    idx = ", ".join("%d, %d, %d" % (int(a), int(b_), int(c)) for a, b_, c in faces)
    pts = ", ".join("(%.5f, %.5f, %.5f)" % (float(x), float(y), float(z)) for x, y, z in v)
    usda = "\n".join([
        "#usda 1.0",
        "(",
        '    defaultPrim = "Model"',
        "    metersPerUnit = 1.0",
        '    upAxis = "Y"',
        ")",
        "",
        'def Xform "Model"',
        "{",
        '    def Mesh "%s"' % name,
        "    {",
        "        uniform bool doubleSided = 1",
        "        int[] faceVertexCounts = [%s]" % counts,
        "        int[] faceVertexIndices = [%s]" % idx,
        "        point3f[] points = [%s]" % pts,
        "        color3f[] primvars:displayColor = [(%.4f, %.4f, %.4f)] (interpolation = \"constant\")" % (r, g, b),
        "        uniform token subdivisionScheme = \"none\"",
        "    }",
        "}",
        "",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo("model.usda", date_time=(2024, 1, 1, 0, 0, 0)), usda.encode("utf-8"))
        z.writestr(zipfile.ZipInfo("model.usdc.marker", date_time=(2024, 1, 1, 0, 0, 0)), b"")
    return buf.getvalue()


# ─────────────────────────── 彩色 3MF（基线材料） ───────────────────────────

_CT = ('<?xml version="1.0" encoding="UTF-8"?>\n'
       '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
       "</Types>")
_RELS = ('<?xml version="1.0" encoding="UTF-8"?>\n'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
         'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
         "</Relationships>")


def stl_to_3mf_colored(stl_path: str, out_path: str, color=DEFAULT_COLOR, title: str = "Owl-cad") -> bool:
    tris = read_tris(stl_path)
    if len(tris) == 0:
        return False
    verts, faces = mesh_adv._weld_index(tris)
    good = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    faces = faces[good]
    hexc = color_hex(color)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        '<metadata name="Title">%s</metadata>' % (str(title).replace("&", "&amp;").replace("<", "&lt;")),
        '<metadata name="Application">Owl-cad</metadata>',
        "<resources>",
        '<basematerials id="1"><base name="material" displaycolor="%s"/></basematerials>' % hexc,
        '<object id="2" type="model" pid="1" pindex="0"><mesh><vertices>',
    ]
    parts.extend('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % (float(x), float(y), float(z)) for x, y, z in verts)
    parts.append("</vertices><triangles>")
    parts.extend('<triangle v1="%d" v2="%d" v3="%d"/>' % (int(a), int(b_), int(c)) for a, b_, c in faces)
    parts.append("</triangles></mesh></object></resources>")
    parts.append('<build><item objectid="2"/></build></model>')
    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("3D/3dmodel.model", "".join(parts))
    os.replace(tmp, out_path)
    return True


# ─────────────────────────── PIL 光栅渲染（GIF 帧） ───────────────────────────

def _prep_render(tris: np.ndarray, max_tris: int = 7000) -> np.ndarray:
    if len(tris) > max_tris:
        from . import mesh_adv as ma
        ratio = 1.0 - max_tris / float(len(tris))
        try:
            out, _ = ma.simplify(tris, max(0.05, min(0.9, ratio)))
            if len(out) > 0:
                return out
        except Exception:  # noqa: BLE001
            return tris[::max(1, len(tris) // max_tris)]
    return tris


def render_frame(tris: np.ndarray, yaw: float = 35.0, pitch: float = 25.0, size: int = 420,
                 color=DEFAULT_COLOR, bg=(246, 248, 251), zoom: float = 0.86, center=None, scale=None):
    """正交投影 + 画家算法光栅化（PIL），返回 PIL.Image。"""
    from PIL import Image, ImageDraw

    r, g, b, _a = parse_color(color)
    base_rgb = (int(r * 255), int(g * 255), int(b * 255))
    img = Image.new("RGB", (size, size), bg)
    if tris is None or len(tris) == 0:
        return img
    flat = tris.reshape(-1, 3)
    if center is None:
        center = (flat.min(axis=0) + flat.max(axis=0)) / 2.0
    center = np.asarray(center, dtype=np.float64)
    ya, pa = math.radians(yaw), math.radians(pitch)
    cz, sz = math.cos(ya), math.sin(ya)
    cx, sx = math.cos(pa), math.sin(pa)
    # 先绕 Z 转 yaw（模型自转），再绕 X 倾斜俯视
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    R = Rx @ Rz
    v = (tris - center) @ R.T                    # view 坐标：y 向上，z 朝向相机
    if scale is None:
        rad = float(np.linalg.norm((flat - center) @ R.T, axis=1).max()) if len(flat) else 1.0
        scale = size * 0.5 * zoom / max(rad, 1e-6)
    cr = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(ln[:, None], 1e-12)
    # 法线朝向相机（z>0）才可见
    front = nrm[:, 2] > 0.0
    depth = v[:, :, 2].mean(axis=1)
    order = np.argsort(depth)
    light = np.array([0.35, 0.55, 0.76])
    light = light / np.linalg.norm(light)
    draw = ImageDraw.Draw(img)
    half = size * 0.5
    for i in order:
        if not front[i]:
            continue
        shade = 0.38 + 0.62 * max(0.0, float(nrm[i] @ light))
        col = (min(255, int(base_rgb[0] * shade + 18)), min(255, int(base_rgb[1] * shade + 18)),
               min(255, int(base_rgb[2] * shade + 18)))
        p = v[i]
        pts = [(half + float(p[k, 0]) * scale, half - float(p[k, 1]) * scale) for k in range(3)]
        draw.polygon(pts, fill=col)
    return img


def frames_to_gif(frames, out_path: str, duration: int = 70, loop: int = 0) -> bool:
    if not frames:
        return False
    pal = [f.convert("P", palette=1, colors=128) for f in frames]
    pal[0].save(out_path, save_all=True, append_images=pal[1:], duration=duration, loop=loop, optimize=False)
    return True


def turntable_gif(tris: np.ndarray, out_path: str, frames: int = 24, size: int = 420, color=DEFAULT_COLOR) -> dict:
    t = _prep_render(tris)
    frames_n = max(8, min(72, int(frames)))
    imgs = [render_frame(t, yaw=360.0 * i / frames_n, pitch=24.0, size=size, color=color) for i in range(frames_n)]
    ok = frames_to_gif(imgs, out_path, duration=80)
    return {"ok": ok, "frames": frames_n, "size": size}


def explode_gif(parts: list[np.ndarray], offsets: list[np.ndarray], out_path: str, frames: int = 18, size: int = 420,
                color=DEFAULT_COLOR, yaw: float = 35.0, pitch: float = 25.0) -> dict:
    """parts: 各零件三角网格；offsets: 爆炸方向向量（终态偏移，mm）。"""
    if not parts:
        return {"ok": False}
    allt = np.concatenate(parts, axis=0)
    flat = allt.reshape(-1, 3)
    center = (flat.min(axis=0) + flat.max(axis=0)) / 2.0
    rad = float(np.linalg.norm(flat - center, axis=1).max())
    max_off = max([float(np.linalg.norm(o)) for o in offsets] + [0.0])
    scale = size * 0.5 * 0.86 / max(rad + max_off, 1e-6)
    frames_n = max(6, min(48, int(frames)))
    imgs = []
    for k in range(frames_n + 1):
        t = k / float(frames_n)
        # 缓入缓出
        s = t * t * (3 - 2 * t)
        moved = [np.asarray(p) + np.asarray(o, dtype=np.float64) * s for p, o in zip(parts, offsets)]
        imgs.append(render_frame(np.concatenate(moved, axis=0), yaw=yaw, pitch=pitch, size=size, color=color,
                                 center=center, scale=scale))
    ok = frames_to_gif(imgs, out_path, duration=90)
    return {"ok": ok, "frames": frames_n + 1, "size": size}
