# -*- coding: utf-8 -*-
"""CADForge 沙箱执行器：在受限子进程中执行 AI / 模板生成的 build123d 脚本并导出文件。

用法:
  python -I worker.py <code.py> <out.stl> <work_dir> [out.step] [out.dxf] [out.flat.svg] [out.drawing.json]

脚本约定:
  result            必填，最终 3D 实体（Part / Solid / Compound）
  flat              可选，钣金展开图（2D 的 Sketch / Face / Edge / Wire / Compound），存在时导出 DXF 与 SVG
  result 之外          无其他要求

stdout 最后一行输出:
  ___RESULT___{"ok": true, "volume": ..., "bbox": [x,y,z], "cyl": [...], "arcs": [...], ...}
  ___RESULT___{"ok": false, "error": "..."}

安全限制:
  - 只允许导入 build123d / cadlib / sheetlib / mechlib / gb / math / itertools 等纯计算模块
  - 屏蔽 open/eval/exec/compile 等内建函数
  - audit hook 禁止子进程、网络、以及工作目录之外的文件写入
"""
import builtins
import json
import math
import os
import sys
import time
import traceback

# -I 隔离模式下脚本目录不在 sys.path 里，手动加入以便加载内置工具箱
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# 在安装 audit hook 之前先把 build123d 和工具箱加载进来（其内部会 import 很多系统模块）
from build123d import export_stl, export_step, export_brep, GeomType, Vector  # noqa: E402
import cadlib  # noqa: E402,F401
import sheetlib  # noqa: E402,F401
import mechlib  # noqa: E402,F401
import gb  # noqa: E402,F401
import featlib  # noqa: E402,F401
from tracer import Tracer  # noqa: E402


# ────────────────────────── 几何分析 ──────────────────────────
def _cyl_face_info(f):
    """解析一个圆柱面：返回 (r, k, c, length, ratio) 或 None。"""
    try:
        ad = f.axis_of_rotation.direction
    except Exception:  # noqa: BLE001
        return None
    comps = [abs(ad.X), abs(ad.Y), abs(ad.Z)]
    k = comps.index(max(comps))
    if comps[k] < 0.98:
        return None
    fb = f.bounding_box()
    fmin = [fb.min.X, fb.min.Y, fb.min.Z]
    fmax = [fb.max.X, fb.max.Y, fb.max.Z]
    length = fmax[k] - fmin[k]
    if length <= 0.05:
        return None
    try:
        r = f.radius
    except Exception:  # noqa: BLE001
        r = None
    try:
        r = float(r) if r is not None else None
    except (TypeError, ValueError):
        r = None
    fc = f.center()
    fcoords = [fc.X, fc.Y, fc.Z]
    try:
        ap = f.axis_of_rotation.position
        pcoords = [ap.X, ap.Y, ap.Z]
    except Exception:  # noqa: BLE001
        pcoords = [(fmin[i] + fmax[i]) / 2.0 for i in range(3)]
    c = [0.0, 0.0, 0.0]
    for i in range(3):
        c[i] = pcoords[i] if i != k else (fmin[k] + fmax[k]) / 2.0
    if r is None or r <= 0.05:
        r = math.sqrt(sum((fcoords[i] - c[i]) ** 2 for i in range(3) if i != k))
    if not (r and r > 0.05):
        return None
    ratio = f.area / (2 * math.pi * r * length)
    return r, k, c, length, ratio


def _extract_cylinders(shape):
    """从最终实体提取圆柱面（孔 / 凸台），供 2D 工程图标注与几何校验使用。"""
    out = []
    arcs = []
    try:
        sb = shape.bounding_box()
        smin = [sb.min.X, sb.min.Y, sb.min.Z]
        smax = [sb.max.X, sb.max.Y, sb.max.Z]
        for f in shape.faces():
            try:
                if f.geom_type != GeomType.CYLINDER:
                    continue
                info = _cyl_face_info(f)
                if not info:
                    continue
                r, k, c, length, ratio = info
                if ratio < 0.72:
                    if ratio < 0.3 or r < 0.75:
                        continue  # 圆角/小弧段，不是孔或凸台
                fc = f.center()
                fcoords = [fc.X, fc.Y, fc.Z]
                ap = list(c)
                ap[k] = fcoords[k]
                rv = [fcoords[i] - ap[i] for i in range(3)]
                rn = math.sqrt(sum(v * v for v in rv)) or 1.0
                delta = min(0.3, max(r * 0.25, 0.05))
                probe = Vector(*[fcoords[i] + rv[i] / rn * delta for i in range(3)])
                try:
                    inside = bool(shape.is_inside(probe))
                except Exception:  # noqa: BLE001
                    inside = True
                kind = "hole" if inside else "boss"
                item = {
                    "d": round(2.0 * r, 2),
                    "axis": "XYZ"[k],
                    "c": [round(c[0], 2), round(c[1], 2), round(c[2], 2)],
                    "len": round(length, 2),
                    "kind": kind,
                }
                if ratio < 0.72:
                    item["through"] = False
                    item["ratio"] = round(ratio, 2)
                    arcs.append(item)
                    continue
                through = False
                if kind == "hole":
                    lo, hi = c[k] - length / 2.0, c[k] + length / 2.0
                    through = (lo <= smin[k] + 0.05) and (hi >= smax[k] - 0.05)
                item["through"] = bool(through)
                out.append(item)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    return out[:100], arcs[:120]


def _count_free_edges(shape):
    """统计「开放边」数量：只被 0 或 1 个面引用的边。封闭实体开放边数为 0。"""
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool

    wrapped = shape.wrapped if hasattr(shape, "wrapped") else shape
    edge_to_faces = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(wrapped, TopAbs_EDGE, TopAbs_FACE, edge_to_faces)
    free = 0
    for i in range(1, edge_to_faces.Extent() + 1):
        edge = TopoDS.Edge_s(edge_to_faces.FindKey(i))
        if BRep_Tool.Degenerated_s(edge):
            continue
        if edge_to_faces.FindFromIndex(i).Extent() < 2:
            free += 1
    return free


# ────────────────────────── 三视图投影（隐线消除） ──────────────────────────
# 视图: 名称 → (投影方向（指向观察者）, 画面 X 方向, 世界 u/v 轴名)
VIEWS = {
    "front": ((0, -1, 0), (1, 0, 0)),
    "top": ((0, 0, 1), (1, 0, 0)),
    "right": ((1, 0, 0), (0, 1, 0)),
    "iso": ((1, -1, 1), (1, 1, 0)),
}


def _project_view(shape, view_dir, x_dir, deflection=0.06):
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection

    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped if hasattr(shape, "wrapped") else shape)
    ax = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*view_dir), gp_Dir(*x_dir))
    algo.Projector(HLRAlgo_Projector(ax))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)

    def grab(getter_names, limit=220, max_pts=4000):
        polys = []
        total = 0
        for name in getter_names:
            try:
                comp = getattr(h, name)()
            except Exception:  # noqa: BLE001
                comp = None
            if comp is None:
                continue
            ex = TopExp_Explorer(comp, TopAbs_EDGE)
            while ex.More() and len(polys) < limit:
                edge = TopoDS.Edge_s(ex.Current())
                try:
                    curve = BRepAdaptor_Curve(edge)
                    d = GCPnts_QuasiUniformDeflection(curve, deflection)
                    if d.IsDone() and d.NbPoints() >= 2:
                        pts = []
                        for i in range(1, d.NbPoints() + 1):
                            pt = d.Value(i)
                            pts.append([round(pt.X(), 2), round(pt.Y(), 2)])
                        polys.append(pts)
                        total += len(pts)
                        if total > max_pts:
                            return polys
                except Exception:  # noqa: BLE001
                    pass
                ex.Next()
        return polys

    # 可见棱线 = 轮廓线 + 光顺可见边；虚线 = 隐藏线
    visible = grab(("VCompound", "OutLineVCompound"))
    hidden = grab(("HCompound", "OutLineHCompound"))
    return {"visible": visible, "hidden": hidden}


def _project_all(shape):
    out = {}
    t0 = time.time()
    for name, (vd, xd) in VIEWS.items():
        if time.time() - t0 > 20:
            out[name] = None
            continue
        try:
            out[name] = _project_view(shape, vd, xd)
        except Exception:  # noqa: BLE001
            out[name] = None
    return out


# ────────────────────────── 特征高亮导出 ──────────────────────────
_HL_TIME_BUDGET = 14.0
_HL_MAX_BYTES = 6 * 1024 * 1024


def _export_highlights(hl, work_dir):
    """把特征树各节点对应的形状导出为粗网格 STL（点击树节点时 3D 着色叠加用）。"""
    ok = set()
    t0 = time.time()
    for sid, shape in hl or []:
        if time.time() - t0 > _HL_TIME_BUDGET:
            break
        path = None
        try:
            path = os.path.join(work_dir, "out.hl.%d.stl" % sid)
            export_stl(shape, path, tolerance=0.02, angular_tolerance=0.2)
            if os.path.isfile(path) and 0 < os.path.getsize(path) <= _HL_MAX_BYTES:
                ok.add(sid)
            elif os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        except BaseException:  # noqa: BLE001
            if path and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            continue
    return ok


def _strip_sids(node, ok):
    if not isinstance(node, dict):
        return
    sid = node.get("sid")
    if sid is not None and sid not in ok:
        node.pop("sid", None)
        node.pop("hlm", None)
    for c in node.get("children") or []:
        _strip_sids(c, ok)


# ────────────────────────── 面/边拾取数据导出 ──────────────────────────
_PICK_TOL = 0.03
_PICK_ANG = 0.25
_PICK_EDGE_DEFL = 0.05
_PICK_MAX_BYTES = 8 * 1024 * 1024
_PICK_TIME_BUDGET = 10.0
_PICK_MAX_FACES = 6000
_PICK_MAX_EDGES = 4000
_PICK_MAX_EDGE_PTS = 96


def _r3(v):
    """保留 4 位小数并把 -0.0 / 极小值归零。"""
    try:
        x = float(v)
    except Exception:  # noqa: BLE001
        return 0.0
    if abs(x) < 5e-5:
        return 0.0
    return round(x, 4)


def _tess_edge(e, deflection=_PICK_EDGE_DEFL, max_pts=_PICK_MAX_EDGE_PTS):
    """把一条 BRep 边离散成折线点列。"""
    pts = None
    try:
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.GCPnts import GCPnts_QuasiUniformDeflection
        w = e.wrapped if hasattr(e, "wrapped") else e
        curve = BRepAdaptor_Curve(w)
        d = GCPnts_QuasiUniformDeflection(curve, deflection)
        if d.IsDone() and d.NbPoints() >= 2:
            pts = []
            for i in range(1, d.NbPoints() + 1):
                pt = d.Value(i)
                pts.append((float(pt.X()), float(pt.Y()), float(pt.Z())))
    except Exception:  # noqa: BLE001
        pts = None
    if not pts:
        try:
            pts = []
            for i in range(17):
                pt = e.position_at(i / 16.0)
                pts.append((float(pt.X), float(pt.Y), float(pt.Z)))
        except Exception:  # noqa: BLE001
            return []
    if len(pts) > max_pts:
        step = (len(pts) - 1) / float(max_pts - 1)
        pts = [pts[int(round(i * step))] for i in range(max_pts)]
    return pts


def _export_pick(shape, path):
    """导出面/边拾取数据（二进制 CFPK）：每个三角面带面编号，每条边为折线。

    布局: "CFPK" | u32 version | u32 metaLen(4 字节对齐) | u32 nTri | u32 nEdgePts
          | meta JSON | Float32 nTri*9 | Uint32 nTri | Float32 nEdgePts*3
    """
    from array import array
    t0 = time.time()
    faces = []
    edges = []
    pos = array("f")
    tri_face = array("I")
    edge_xyz = array("f")
    n_pts = 0

    try:
        shape.mesh(_PICK_TOL, _PICK_ANG)
    except Exception:  # noqa: BLE001
        pass

    all_faces = []
    try:
        all_faces = list(shape.faces())
    except Exception:  # noqa: BLE001
        all_faces = []
    solids = []
    try:
        solids = list(shape.solids())
    except Exception:  # noqa: BLE001
        solids = []
    part_of = None
    part_labels = []
    if len(solids) > 1:
        try:
            cnt = [len(list(s.faces())) for s in solids]
            if sum(cnt) == len(all_faces) and all(c >= 0 for c in cnt):
                part_of = []
                for i, c in enumerate(cnt):
                    part_of.extend([i] * c)
            for s in solids:
                try:
                    part_labels.append(str(getattr(s, "label", "") or "").strip()[:40])
                except Exception:  # noqa: BLE001
                    part_labels.append("")
        except Exception:  # noqa: BLE001
            part_of = None

    for fi, f in enumerate(all_faces):
        if len(faces) >= _PICK_MAX_FACES or time.time() - t0 > _PICK_TIME_BUDGET * 0.72:
            break
        try:
            verts, tris = f.tessellate(_PICK_TOL, _PICK_ANG)
            if not tris:
                continue
            fid = len(faces)
            n_before = len(tri_face)
            fpos = array("f")
            for tr in tris:
                a, b, c = verts[tr[0]], verts[tr[1]], verts[tr[2]]
                fpos.extend((_r3(a.X), _r3(a.Y), _r3(a.Z), _r3(b.X), _r3(b.Y), _r3(b.Z),
                             _r3(c.X), _r3(c.Y), _r3(c.Z)))
            nt = len(fpos) // 9
            if nt <= 0:
                continue
            pos.extend(fpos)
            tri_face.extend([fid] * nt)
            gt = getattr(f, "geom_type", None)
            tn = str(gt).split(".")[-1].lower() if gt is not None else "other"
            m = {"t": tn, "a": round(float(f.area), 2), "s": n_before, "n": nt}
            try:
                if tn == "plane":
                    nv = f.normal_at()
                    m["nrm"] = [_r3(nv.X), _r3(nv.Y), _r3(nv.Z)]
                elif tn == "cylinder":
                    m["r"] = round(float(f.radius), 3)
                    try:
                        ad = f.axis_of_rotation.direction
                        m["ax"] = [_r3(ad.X), _r3(ad.Y), _r3(ad.Z)]
                    except Exception:  # noqa: BLE001
                        pass
                    fb = f.bounding_box()
                    m["l"] = round(float(max(fb.size.X, fb.size.Y, fb.size.Z)), 2)
                elif tn == "sphere":
                    m["r"] = round(float(f.radius), 3)
            except Exception:  # noqa: BLE001
                pass
            if part_of is not None and fi < len(part_of):
                m["p"] = part_of[fi]
            faces.append(m)
        except Exception:  # noqa: BLE001
            continue

    all_edges = []
    try:
        all_edges = list(shape.edges())
    except Exception:  # noqa: BLE001
        all_edges = []
    for ei, e in enumerate(all_edges):
        if len(edges) >= _PICK_MAX_EDGES or time.time() - t0 > _PICK_TIME_BUDGET:
            break
        try:
            if getattr(e, "length", 0) <= 1e-4:
                continue
            pts = _tess_edge(e)
            if len(pts) < 2:
                continue
            gt = getattr(e, "geom_type", None)
            tn = str(gt).split(".")[-1].lower() if gt is not None else "other"
            m = {"t": tn, "l": round(float(e.length), 2), "s": n_pts, "n": len(pts)}
            if tn in ("circle", "ellipse"):
                try:
                    m["r"] = round(float(e.radius), 3)
                except Exception:  # noqa: BLE001
                    pass
                p0, p1 = pts[0], pts[-1]
                m["closed"] = bool(abs(p0[0] - p1[0]) + abs(p0[1] - p1[1]) + abs(p0[2] - p1[2]) < 1e-3)
            for x, y, z in pts:
                edge_xyz.extend((_r3(x), _r3(y), _r3(z)))
                n_pts += 1
            edges.append(m)
        except Exception:  # noqa: BLE001
            continue

    n_tri = len(tri_face)
    if n_tri <= 0:
        return None
    meta = {"v": 1, "faces": faces, "edges": edges, "nTri": n_tri, "nEdgePts": n_pts,
            "parts": [lb for lb in part_labels]}
    mb = json.dumps(meta, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(mb) % 4:
        mb += b" " * (4 - len(mb) % 4)
    total = 16 + len(mb) + len(pos) * 4 + len(tri_face) * 4 + len(edge_xyz) * 4
    if total > _PICK_MAX_BYTES:
        return None
    import struct
    with open(path, "wb") as fp:
        fp.write(b"CFPK")
        fp.write(struct.pack("<IIII", 1, len(mb), n_tri, n_pts))
        fp.write(mb)
        pos.tofile(fp)
        tri_face.tofile(fp)
        edge_xyz.tofile(fp)
    return {"faces": len(faces), "edges": len(edges), "tris": n_tri, "bytes": total}


# ────────────────────────── 沙箱 ──────────────────────────
ALLOWED_MODULES = {
    "build123d", "cadlib", "sheetlib", "mechlib", "gb", "featlib", "math", "itertools", "functools",
    "collections", "numbers", "decimal", "fractions", "random", "statistics", "typing",
    "dataclasses", "enum", "copy", "operator", "string", "re",
}
BLOCKED_BUILTINS = {
    "open", "eval", "exec", "compile", "input", "breakpoint", "exit", "quit",
    "help", "__import__", "memoryview", "globals", "locals", "vars",
}
BLOCKED_EVENTS = {
    "os.system", "subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn",
    "os.fork", "os.forkpty", "os.kill", "socket.connect", "socket.bind",
    "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname",
    "urllib.Request", "ctypes.dlopen", "ctypes.dlsym",
}
FS_EVENTS = {
    "os.remove", "os.unlink", "os.rename", "os.mkdir", "os.rmdir", "os.chmod",
    "os.chown", "os.truncate", "os.symlink", "os.link", "os.utime",
}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _export_flat(flat, dxf_path, svg_path):
    """导出钣金展开图：DXF（含轮廓/折弯线/孔图层）与 SVG 预览。"""
    from build123d import ExportDXF, ExportSVG, Unit, Compound, Shape, Edge, Wire, LineType
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    ok_dxf = ok_svg = False
    if flat is None:
        return ok_dxf, ok_svg
    # 允许 flat 为 dict: {"outline": shape, "bend": shape, "holes": shape}
    if isinstance(flat, dict):
        outline = flat.get("outline")
        bend = flat.get("bend")
        holes = flat.get("holes")
        others = [(k.upper(), v) for k, v in flat.items() if k not in ("outline", "bend", "holes") and v is not None]
    else:
        outline, bend, holes, others = flat, None, None, []
    shapes = [(n, s) for n, s in (("OUTLINE", outline), ("BEND", bend), ("HOLES", holes)) if s is not None] + others
    shapes = [(n, s) for n, s in shapes if hasattr(s, "wrapped")]
    if not shapes:
        return ok_dxf, ok_svg

    def _edges(shape):
        """把任意 2D/边集合转成 Compound(Edge) 列表，保证导出器可迭代。"""
        out = []
        try:
            if hasattr(shape, "edges"):
                out = list(shape.edges())
        except Exception:  # noqa: BLE001
            out = []
        if not out:
            try:
                wrapped = shape.wrapped if hasattr(shape, "wrapped") else shape
                ex = TopExp_Explorer(wrapped, TopAbs_EDGE)
                from build123d import Edge as _E
                while ex.More():
                    out.append(_E(TopoDS.Edge_s(ex.Current())))
                    ex.Next()
            except Exception:  # noqa: BLE001
                pass
        return out

    prepared = []
    for name, s in shapes:
        eds = _edges(s)
        if not eds:
            continue
        if len(eds) == 1:
            prepared.append((name, eds[0]))
        else:
            prepared.append((name, Compound(children=eds)))

    if dxf_path:
        try:
            ex = ExportDXF()
            names = {n for n, _ in prepared}
            try:
                if "OUTLINE" in names:
                    ex.add_layer("OUTLINE", line_weight=0.5)
                if "BEND" in names:
                    ex.add_layer("BEND", color=1, line_type=LineType.DASHED)
                if "HOLES" in names:
                    ex.add_layer("HOLES", line_weight=0.25)
            except Exception:  # noqa: BLE001
                pass
            for name, s in prepared:
                ex.add_shape(s, layer=name)
            ex.write(dxf_path)
            ok_dxf = os.path.isfile(dxf_path) and os.path.getsize(dxf_path) > 0
        except Exception:  # noqa: BLE001
            ok_dxf = False
    if svg_path:
        try:
            ex = ExportSVG(unit=Unit.MM, scale=1.0, margin=4)
            names = []
            for n, _ in prepared:
                if n not in names:
                    names.append(n)
            for name in names:
                try:
                    if name == "BEND":
                        ex.add_layer(name, fill_color=None, line_color=(200, 60, 60), line_weight=0.25, line_type=LineType.DASHED)
                    elif name == "HOLES":
                        ex.add_layer(name, fill_color=None, line_color=(30, 30, 30), line_weight=0.3)
                    else:
                        ex.add_layer(name, fill_color=None, line_color=(15, 15, 15), line_weight=0.5)
                except Exception:  # noqa: BLE001
                    pass
            for name, s in prepared:
                try:
                    ex.add_shape(s, layer=name)
                except Exception:  # noqa: BLE001
                    ex.add_shape(s)
            ex.write(svg_path)
            ok_svg = os.path.isfile(svg_path) and os.path.getsize(svg_path) > 0
        except Exception:  # noqa: BLE001
            ok_svg = False
    return ok_dxf, ok_svg


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    code_path, out_path, work_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    step_path = sys.argv[4] if len(sys.argv) > 4 else None
    dxf_path = sys.argv[5] if len(sys.argv) > 5 else None
    flat_svg_path = sys.argv[6] if len(sys.argv) > 6 else None
    drawing_path = sys.argv[7] if len(sys.argv) > 7 else None
    pick_path = sys.argv[8] if len(sys.argv) > 8 else None
    work_dir = os.path.realpath(work_dir)

    def under_work(p):
        try:
            if isinstance(p, bytes):
                p = p.decode("utf-8", "replace")
            if not isinstance(p, str):
                return False
            rp = os.path.realpath(p)
            return rp == work_dir or rp.startswith(work_dir + os.sep)
        except Exception:  # noqa: BLE001
            return False

    def audit(event, args):
        if event in BLOCKED_EVENTS:
            raise PermissionError("禁止的操作: " + event)
        if event == "open":
            path, mode, flags = args
            writing = False
            if isinstance(mode, str):
                writing = any(c in mode for c in "wax+")
            elif isinstance(flags, int):
                writing = bool(flags & WRITE_FLAGS)
            if writing and not under_work(path):
                raise PermissionError("禁止写入文件: %r" % (path,))
        elif event in FS_EVENTS:
            for a in args[:2]:
                if isinstance(a, (str, bytes)) and not under_work(a):
                    raise PermissionError("禁止修改文件: %r" % (a,))

    real_import = builtins.__import__

    def guarded_import(name, g=None, l=None, fromlist=(), level=0):
        top = name.split(".")[0]
        if level != 0 or top not in ALLOWED_MODULES:
            raise ImportError("不允许导入模块: " + name)
        return real_import(name, g, l, fromlist, level)

    safe_builtins = {k: v for k, v in vars(builtins).items() if k not in BLOCKED_BUILTINS}
    safe_builtins["__import__"] = guarded_import

    try:
        with open(code_path, "r", encoding="utf-8") as f:
            code = f.read()
        sys.addaudithook(audit)

        ns = {"__builtins__": safe_builtins, "__name__": "__main__", "__file__": "<cadforge>"}
        # 特征树追踪：脚本 AST 插桩后执行（失败则回退执行原始脚本，不影响建模结果）
        tr = None
        try:
            tr = Tracer(code)
            ns.update({"__ft_c__": tr.call, "__ft_a__": tr.attr, "__ft_b__": tr.bin,
                       "__ft_u__": tr.assign_end, "__ft_t__": tr.assign_begin})
            code_obj = tr.code_obj
        except BaseException:  # noqa: BLE001
            tr = None
            code_obj = compile(code, "<cadforge>", "exec")
        exec(code_obj, ns)  # noqa: S102

        result = ns.get("result")
        if result is None:
            raise ValueError("脚本没有把最终实体赋值给变量 result")

        vol = float(result.volume)
        try:
            area = float(result.area)
        except Exception:  # noqa: BLE001
            area = 0.0
        try:
            cen = result.center()
            centroid = [round(float(cen.X), 2), round(float(cen.Y), 2), round(float(cen.Z), 2)]
        except Exception:  # noqa: BLE001
            centroid = None
        res_bb = result.bounding_box()
        sz = res_bb.size
        bbox = [round(float(sz.X), 2), round(float(sz.Y), 2), round(float(sz.Z), 2)]
        if not (vol > 0) or min(bbox) <= 0:
            raise ValueError("生成了空实体或退化几何")
        export_stl(result, out_path)
        if not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
            raise RuntimeError("STL 导出失败（文件为空）")

        step_ok = False
        if step_path:
            try:
                export_step(result, step_path)
                step_ok = os.path.isfile(step_path) and os.path.getsize(step_path) > 0
            except Exception:  # noqa: BLE001
                step_ok = False

        # 钣金展开图（可选）
        flat_dxf_ok = flat_svg_ok = False
        flat = ns.get("flat")
        if flat is not None and (dxf_path or flat_svg_path):
            try:
                flat_dxf_ok, flat_svg_ok = _export_flat(flat, dxf_path, flat_svg_path)
            except Exception:  # noqa: BLE001
                flat_dxf_ok = flat_svg_ok = False

        # 三视图投影 JSON（可选，供后端生成 SVG 工程图）
        drawing_ok = False
        if drawing_path:
            try:
                with open(drawing_path, "w", encoding="utf-8") as f:
                    json.dump(_project_all(result), f, ensure_ascii=False)
                drawing_ok = os.path.isfile(drawing_path) and os.path.getsize(drawing_path) > 0
            except Exception:  # noqa: BLE001
                drawing_ok = False

        # 面/边拾取数据（可选）
        pick_stats = None
        if pick_path:
            try:
                pick_stats = _export_pick(result, pick_path)
            except BaseException:  # noqa: BLE001
                pick_stats = None

        cyl, arcs = _extract_cylinders(result)
        try:
            valid = bool(result.is_valid)
        except Exception:  # noqa: BLE001
            valid = True
        try:
            n_solids = len(result.solids())
        except Exception:  # noqa: BLE001
            n_solids = 0
        try:
            free_edges = _count_free_edges(result)
            watertight = (free_edges == 0)
        except Exception:  # noqa: BLE001
            free_edges, watertight = None, None
        payload = {
            "ok": True, "volume": round(vol, 2), "area": round(area, 2), "centroid": centroid, "bbox": bbox, "step": step_ok, "cyl": cyl,
            "arcs": arcs,
            "bmin": [round(float(v), 2) for v in (res_bb.min.X, res_bb.min.Y, res_bb.min.Z)],
            "valid": valid, "solids": n_solids,
            "free_edges": free_edges, "watertight": watertight,
            "flat": bool(flat_dxf_ok or flat_svg_ok), "flat_dxf": bool(flat_dxf_ok),
            "flat_svg": bool(flat_svg_ok), "drawing": bool(drawing_ok),
        }
        if pick_stats:
            payload["pick"] = pick_stats
        if tr is not None:
            try:
                tree = tr.build(result)
                if tree:
                    try:
                        ok_sids = _export_highlights(getattr(tr, "hl", None), work_dir)
                    except BaseException:  # noqa: BLE001
                        ok_sids = set()
                    _strip_sids(tree.get("root"), ok_sids)
                    tree["hl"] = len(ok_sids)
                    payload["tree"] = tree
            except BaseException:  # noqa: BLE001
                pass
        print("___RESULT___" + json.dumps(payload, ensure_ascii=False))
    except BaseException as e:  # noqa: BLE001
        lines = traceback.format_exc().strip().splitlines()
        tail = "\n".join(lines[-6:])
        err = ("%s: %s\n%s" % (type(e).__name__, e, tail))[:1500]
        print("___RESULT___" + json.dumps({"ok": False, "error": err}, ensure_ascii=False))


if __name__ == "__main__":
    main()
