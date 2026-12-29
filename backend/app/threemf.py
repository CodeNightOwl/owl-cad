"""STL → 3MF（3D Manufacturing Format，OPC zip 包）。"""
from __future__ import annotations

import os
import re
import struct
import zipfile
from xml.sax.saxutils import escape

_CT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    "</Relationships>"
)


def read_stl(path: str) -> list[tuple[float, ...]]:
    """返回三角形列表，每项 9 个浮点数（3 顶点 xyz）。"""
    with open(path, "rb") as f:
        data = f.read()
    tris: list[tuple[float, ...]] = []
    n = len(data)
    if n >= 84:
        cnt = struct.unpack_from("<I", data, 80)[0]
        if 84 + cnt * 50 == n:
            off = 84
            for _ in range(cnt):
                tris.append(struct.unpack_from("<9f", data, off + 12))
                off += 50
            return tris
    txt = data.decode("utf-8", "ignore")
    nums = re.findall(r"vertex\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)", txt)
    for i in range(0, len(nums) - 2, 3):
        tris.append(tuple(float(x) for p in nums[i:i + 3] for x in p))
    return tris


def stl_to_3mf(stl_path: str, out_path: str, title: str = "Owl-cad") -> bool:
    tris = read_stl(stl_path)
    if not tris:
        return False
    vmap: dict[tuple, int] = {}
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for t in tris:
        idx = []
        for k in (0, 3, 6):
            key = (round(t[k], 4), round(t[k + 1], 4), round(t[k + 2], 4))
            vi = vmap.get(key)
            if vi is None:
                vi = len(verts)
                vmap[key] = vi
                verts.append(key)
            idx.append(vi)
        if idx[0] != idx[1] and idx[1] != idx[2] and idx[0] != idx[2]:
            faces.append((idx[0], idx[1], idx[2]))

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        f'<metadata name="Title">{escape(title)}</metadata>',
        '<metadata name="Application">Owl-cad</metadata>',
        "<resources>",
        '<object id="1" type="model"><mesh><vertices>',
    ]
    parts.extend(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in verts)
    parts.append("</vertices><triangles>")
    parts.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces)
    parts.append("</triangles></mesh></object></resources>")
    parts.append('<build><item objectid="1"/></build></model>')
    model_xml = "".join(parts)

    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("3D/3dmodel.model", model_xml)
    os.replace(tmp, out_path)
    return True
