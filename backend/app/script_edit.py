# -*- coding: utf-8 -*-
"""源码级特征编辑：解析顶层语句、改数值/参数、抑制/启用、回滚、插入特征、重排序与依赖分析。

全部操作基于 Python AST，不执行用户脚本；是否几何有效由调用方用沙箱验证。
"""
from __future__ import annotations

import ast
import math
import re

_BUILTINS = set(dir(__builtins__)) if not isinstance(__builtins__, dict) else set(__builtins__.keys())
_BUILTINS |= {"True", "False", "None"}
_MATH_NAMES = {"math", "pi", "sin", "cos", "tan", "sqrt", "radians", "degrees", "ceil", "floor", "fabs", "pow"}


def _fmt(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if not math.isfinite(f):
        raise ValueError("数值必须是有限数")
    is_int = isinstance(v, int) or (isinstance(v, str) and re.match(r"^-?\d+$", v.strip()) is not None)
    if abs(f - round(f)) < 1e-9:
        return "%d" % int(round(f)) if is_int else "%.1f" % f
    return ("%.6f" % f).rstrip("0").rstrip(".")


def _line_offsets(src: str):
    offs = [0]
    for ln in src.splitlines(keepends=True):
        offs.append(offs[-1] + len(ln))
    return offs


def _char_col(line_text: str, byte_col: int) -> int:
    return len(line_text.encode("utf-8")[:byte_col].decode("utf-8", "ignore"))


def _node_span(src: str, node) -> tuple[int, int]:
    lines = src.splitlines(keepends=True)
    offs = _line_offsets(src)
    l1, c1 = node.lineno - 1, _char_col(lines[node.lineno - 1], node.col_offset)
    l2, c2 = node.end_lineno - 1, _char_col(lines[node.end_lineno - 1], node.end_col_offset)
    return offs[l1] + c1, offs[l2] + c2


def _stmt_span(src: str, stmt) -> tuple[int, int]:
    """语句完整文本范围（含前导缩进到行首、结尾换行前）。"""
    lines = src.splitlines(keepends=True)
    offs = _line_offsets(src)
    start = offs[stmt.lineno - 1]
    last = lines[stmt.end_lineno - 1]
    body = last.rstrip("\r\n")
    end = offs[stmt.end_lineno - 1] + len(body)
    return start, end


def _is_suppressed_block(stmt) -> bool:
    if not isinstance(stmt, ast.If):
        return False
    t = stmt.test
    if not (isinstance(t, ast.Constant) and t.value is False):
        return False
    try:
        seg = ast.get_source_segment(_CUR_SRC, stmt) or ""
    except Exception:  # noqa: BLE001
        seg = ""
    return "owl-suppressed" in seg.splitlines()[0] if seg else False


_CUR_SRC = ""


def _names_used(stmt) -> set[str]:
    out = set()
    for n in ast.walk(stmt):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            out.add(n.id)
    return out - _BUILTINS


def _names_store(stmt) -> set[str]:
    out = set()
    for n in ast.walk(stmt):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Param)):
            out.add(n.id)
    for n in ast.walk(stmt):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.add(n.name)
        if isinstance(n, ast.Import):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        if isinstance(n, ast.ImportFrom):
            for a in n.names:
                if a.name != "*":
                    out.add(a.asname or a.name)
    return out


def _call_name(node) -> str:
    fn = node.func if isinstance(node, ast.Call) else None
    if fn is None:
        return ""
    if isinstance(fn, ast.Name):
        return fn.id
    if isinstance(fn, ast.Attribute):
        base = fn.value
        if isinstance(base, ast.Name):
            return "%s.%s" % (base.id, fn.attr)
        return fn.attr
    return ""


def _first_call(stmt) -> str:
    if isinstance(stmt, (ast.With, ast.For, ast.If)):
        inner = getattr(stmt, "body", [])
        for s in inner:
            if not isinstance(s, (ast.Pass,)):
                c = _first_call(s)
                if c:
                    return c
        return ""
    if not isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr)):
        return ""
    val = getattr(stmt, "value", None)
    if isinstance(val, ast.Call):
        return _call_name(val)
    # x = result + corner_bosses(...) → 找最外层出现的首个已知函数调用
    for n in ast.walk(stmt):
        if isinstance(n, ast.Call):
            nm = _call_name(n)
            if nm and nm not in ("range", "float", "int", "str", "print"):
                return nm
    return ""


class _LiteralCollector(ast.NodeVisitor):
    """收集语句内可编辑的数值字面量，并尽量给出可读标签。"""

    def __init__(self):
        self.items: list[dict] = []
        self.parents: dict[int, ast.AST] = {}

    def collect(self, stmt):
        self._map(stmt, None)
        self._walk(stmt)
        return self.items

    def _map(self, node, parent):
        self.parents[id(node)] = parent
        for ch in ast.iter_child_nodes(node):
            self._map(ch, node)

    def _label(self, node):
        p = self.parents.get(id(node))
        if isinstance(p, ast.UnaryOp) and isinstance(p.op, ast.USub):
            node = p
            p = self.parents.get(id(p))
        # 找到最近的 Call
        cur = p
        depth = 0
        while cur is not None and not isinstance(cur, ast.Call) and depth < 2:
            cur = self.parents.get(id(cur))
            depth += 1
        if isinstance(cur, ast.Call):
            nm = _call_name(cur)
            for kw in cur.keywords:
                if kw.arg and self._contains(kw.value, node):
                    return "%s(%s=)" % (nm, kw.arg)
            for i, a in enumerate(cur.args):
                if self._contains(a, node):
                    return "%s(参数%d)" % (nm, i + 1)
            return nm or "数值"
        if isinstance(p, ast.keyword) and p.arg:
            return p.arg
        if isinstance(p, ast.Assign):
            for t in p.targets:
                if isinstance(t, ast.Name):
                    return t.id
        if isinstance(p, ast.Subscript) or isinstance(self.parents.get(id(p)), ast.Subscript):
            return "下标/坐标"
        return "数值"

    @staticmethod
    def _contains(container, target) -> bool:
        if container is target:
            return True
        for n in ast.walk(container):
            if n is target:
                return True
        return False

    def _walk(self, node):
        if isinstance(node, ast.Constant) and _is_number(node.value) and not isinstance(node.value, bool):
            self.items.append({"node": node, "label": self._label(node), "value": node.value})
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
                and _is_number(node.operand.value) and not isinstance(node.operand.value, bool):
            self.items.append({"node": node, "label": self._label(node), "value": -node.operand.value})
            return
        for ch in ast.iter_child_nodes(node):
            if isinstance(node, ast.JoinedStr):
                continue
            self._walk(ch)


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def parse_features(code: str) -> list[dict]:
    """返回顶层可编辑特征（排除 import / 简单数值常量赋值）。"""
    global _CUR_SRC
    _CUR_SRC = code or ""
    src = code or ""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [{"index": 0, "line": e.lineno or 1, "end_line": e.lineno or 1, "error": "语法错误：%s" % e.msg,
                 "is_feature": False, "text": "", "numeric": [], "variables": [], "suppressed": False, "call": ""}]
    feats: list[dict] = []
    var_table: dict[str, float | None] = {}
    defined: set[str] = set()
    idx = 0
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            defined |= _names_store(stmt)
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined |= _names_store(stmt)
            continue
        sup = False
        inner = [stmt]
        if _is_suppressed_block(stmt):
            sup = True
            inner = stmt.body
        num_items = []
        calls = []
        uses = set()
        stores = set()
        for s in inner:
            uses |= _names_used(s)
            stores |= _names_store(s)
            calls.append(_first_call(s))
        # 收集数值字面量（用第一层语句）
        coll = _LiteralCollector()
        for s in inner:
            for it in coll.collect(s):
                num_items.append(it)
        # 简单数值常量赋值不当作特征（顶部参数由参数面板管理）
        is_const = False
        if len(inner) == 1 and isinstance(inner[0], (ast.Assign, ast.AnnAssign)):
            val = inner[0].value
            if val is not None and not any(isinstance(n, ast.Call) for n in ast.walk(val)):
                targets = inner[0].targets if isinstance(inner[0], ast.Assign) else [inner[0].target]
                if all(isinstance(t, ast.Name) for t in targets):
                    is_const = True
                    try:
                        v = _safe_eval(val, var_table)
                    except Exception:  # noqa: BLE001
                        v = None
                    for t in targets:
                        var_table[t.id] = v
                    defined |= {t.id for t in targets}
        # 依赖：使用但未在本语句赋值、且此前已定义的变量
        deps = sorted(n for n in uses if n in defined and n not in stores)
        # 数值字段
        nums = []
        for ni, it in enumerate(num_items):
            node = it["node"]
            a, b = _node_span(src, node)
            nums.append({"id": "n%d" % ni, "label": it["label"], "value": it["value"],
                         "line": node.lineno, "span": [a, b]})
        start, end = stmt.lineno, stmt.end_lineno
        text = src.splitlines()[start - 1:end]
        raw = "\n".join(text)
        if len(raw) > 400:
            raw = raw[:400] + "…"
        fn = next((c for c in calls if c), "")
        is_feat = not is_const and (fn != "" or bool(stores))
        if not is_const:
            defined |= stores
            feats.append({
                "index": idx, "line": start, "end_line": end, "call": fn, "target": ",".join(sorted(stores)),
                "text": raw, "numeric": nums, "is_feature": is_feat, "suppressed": sup,
                "deps": deps, "uses": sorted(uses), "stores": sorted(stores),
            })
            idx += 1
    return feats


def feature_list(code: str) -> list[dict]:
    """前端用：去掉内部 span 字段。"""
    out = []
    for f in parse_features(code):
        g = dict(f)
        g["numeric"] = [{k: v for k, v in n.items() if k != "span"} for n in f.get("numeric") or []]
        out.append(g)
    return out


def _top_stmt_at(tree, line: int):
    best = None
    for stmt in tree.body:
        if stmt.lineno <= line <= stmt.end_lineno:
            best = stmt
            break
        if stmt.lineno <= line:
            best = stmt
    return best


def _top_stmt_containing_exact(tree, line: int):
    for stmt in tree.body:
        if stmt.lineno == line:
            return stmt
    return _top_stmt_at(tree, line)


def feature_numeric(code: str, line: int) -> dict:
    """按语句起始行号读取该语句的可编辑数值列表。"""
    for f in parse_features(code):
        if f["line"] == line:
            return f
    return {}


def edit_feature(code: str, line: int, values: dict | None = None, suppress: bool | None = None) -> str:
    """修改指定特征行（起始行）的数值参数；suppress=True 抑制 / False 恢复。"""
    global _CUR_SRC
    src = code or ""
    _CUR_SRC = src
    tree = ast.parse(src)
    target = None
    for stmt in tree.body:
        if stmt.lineno == line:
            target = stmt
            break
    if target is None:
        # 允许传入语句内部的行号
        target = _top_stmt_at(tree, line)
    if target is None:
        raise ValueError("未找到第 %s 行的特征" % line)
    actual_line = target.lineno
    # 若目标是抑制块，取其内部原始语句来改参数
    is_sup = _is_suppressed_block(target)
    work = target.body[0] if is_sup and len(target.body) == 1 else target
    edits: list[tuple[int, int, str]] = []
    if values:
        coll = _LiteralCollector()
        items = coll.collect(work)
        by_id = {"n%d" % i: it for i, it in enumerate(items)}
        for k, raw in (values or {}).items():
            it = by_id.get(str(k))
            if it is None:
                continue
            try:
                fv = float(raw)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(fv):
                continue
            a, b = _node_span(src, it["node"])
            edits.append((a, b, _fmt(fv)))
    out = src
    if edits:
        # 去重并按偏移倒序替换
        seen = set()
        for a, b, rep in sorted(edits, key=lambda x: -x[0]):
            if (a, b) in seen:
                continue
            seen.add((a, b))
            out = out[:a] + rep + out[b:]
    if suppress is not None:
        # 重新解析（偏移可能已变）
        tree2 = ast.parse(out)
        t2 = None
        for stmt in tree2.body:
            if stmt.lineno == actual_line:
                t2 = stmt
                break
        if t2 is None:
            raise ValueError("未找到特征")
        a, b = _stmt_span(out, t2)
        seg = out[a:b]
        cur_sup = _is_suppressed_block(t2)
        if suppress and not cur_sup:
            body = seg
            indented = "\n".join("    " + ln for ln in body.splitlines())
            new_seg = "if False:  # owl-suppressed\n" + indented
            out = out[:a] + new_seg + out[b:]
        elif not suppress and cur_sup:
            # 取 If 体内语句并去掉 4 空格缩进
            inner = t2.body
            ia = _line_offsets(out)[inner[0].lineno - 1]
            ib = _line_offsets(out)[inner[-1].end_lineno - 1] + len(out.splitlines(keepends=True)[inner[-1].end_lineno - 1].rstrip("\r\n"))
            body_txt = out[ia:ib]
            ded = "\n".join(ln[4:] if ln.startswith("    ") else ln for ln in body_txt.splitlines())
            out = out[:a] + ded + out[b:]
    return out


def prefix_until(code: str, line: int) -> str:
    """只保留到指定特征（含）的顶层语句，用于回滚预览。"""
    src = code or ""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        raise ValueError("脚本语法错误：%s" % e.msg)
    kept = []
    lines = src.splitlines(keepends=True)
    for stmt in tree.body:
        if stmt.lineno <= line:
            kept.append((stmt.lineno, stmt.end_lineno))
        else:
            break
    if not kept:
        raise ValueError("该位置之前没有可执行语句")
    # 保留语句区间，并把跳过的区域裁掉（保留 import 等自然包含在开头）
    out_lines: list[str] = []
    cur = 1
    for a, b in kept:
        if a > cur:
            out_lines.extend(lines[cur - 1:a - 1])
        out_lines.extend(lines[a - 1:b])
        cur = b + 1
    # 若末尾截断在赋值表达式中间，检查 result 是否存在
    text = "".join(out_lines)
    if not re.search(r"^\s*result\s*=", text, re.M):
        # 可能 result 由更早的 chain 构建，找最后一个赋值
        pass
    return text


def insert_lines_after(code: str, line: int, snippet: str) -> str:
    src = code or ""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        raise ValueError("脚本语法错误：%s" % e.msg)
    stmt = None
    for s in tree.body:
        if s.lineno <= line <= s.end_lineno:
            stmt = s
            break
    if stmt is None:
        for s in tree.body:
            if s.lineno <= line:
                stmt = s
    if stmt is None:
        return src.rstrip("\n") + "\n" + snippet.rstrip("\n") + "\n"
    lines = src.splitlines(keepends=True)
    at = stmt.end_lineno  # 0-based index after this line
    ins = snippet.rstrip("\n") + "\n"
    out = "".join(lines[:at]) + ins + "".join(lines[at:])
    return out


def append_lines(code: str, snippet: str) -> str:
    return (code or "").rstrip("\n") + "\n\n" + snippet.rstrip("\n") + "\n"


def _selector_expr(selector: str, params: dict) -> str:
    sel = (selector or "all").lower()
    if sel == "vertical":
        return "result.edges().filter_by(Axis.Z)"
    if sel == "horizontal":
        return "result.edges().filter_by(Axis.X) + result.edges().filter_by(Axis.Y)"
    if sel == "top":
        return "result.edges().group_by(Axis.Z)[-1]"
    if sel == "bottom":
        return "result.edges().group_by(Axis.Z)[0]"
    if sel == "circle":
        return "result.edges().filter_by(GeomType.CIRCLE)"
    if sel == "near":
        x, y, z = (float(params.get(k, 0) or 0) for k in ("x", "y", "z"))
        tol = float(params.get("tol", 2.0) or 2.0)
        return "[e for e in result.edges() if (e.center() - Vector(%s, %s, %s)).length <= %s]" % (
            _fmt(x), _fmt(y), _fmt(z), _fmt(tol))
    if sel == "nearest":
        x, y, z = (float(params.get(k, 0) or 0) for k in ("x", "y", "z"))
        return ("(lambda _es: [min(_es, key=lambda e: (e.center() - Vector(%s, %s, %s)).length)] if _es else [])"
                "(list(result.edges()))") % (_fmt(x), _fmt(y), _fmt(z))
    return "result.edges()"


def op_snippet(kind: str, params: dict | None = None) -> str:
    """生成高级特征代码片段（直接操作 result）。"""
    p = params or {}
    k = (kind or "").lower()
    F = float
    def g(key, default=0.0):
        try:
            return float(p.get(key, default))
        except (TypeError, ValueError):
            return float(default)

    def vec3(key):
        v = p.get(key)
        if isinstance(v, (list, tuple)) and len(v) >= 3:
            try:
                return tuple(float(v[i]) for i in range(3))
            except (TypeError, ValueError):
                return None
        return None

    if k == "fillet":
        sel = _selector_expr(str(p.get("selector") or "vertical"), p)
        r = _fmt(g("radius", 1.0))
        return ("_edges = %s\nif len(_edges) == 0:\n    raise ValueError('没有选到可倒圆的边')\n"
                "try:\n    result = fillet(_edges, radius=%s)\n"
                "except Exception as _e:\n    raise ValueError('倒圆失败：所选边过短、相邻面过小或与相邻特征冲突，请减小半径（当前 %s mm）') from _e") % (sel, r, r)
    if k == "chamfer":
        sel = _selector_expr(str(p.get("selector") or "vertical"), p)
        ln = _fmt(g("length", 1.0))
        l2 = g("length2", 0.0)
        if l2 > 0 and abs(l2 - g("length", 1.0)) > 1e-9:
            call = "chamfer(_edges, length=%s, length2=%s)" % (ln, _fmt(l2))
            cur = "%s / %s" % (ln, _fmt(l2))
        else:
            call = "chamfer(_edges, length=%s)" % ln
            cur = ln
        return ("_edges = %s\nif len(_edges) == 0:\n    raise ValueError('没有选到可倒角的边')\n"
                "try:\n    result = %s\n"
                "except Exception as _e:\n    raise ValueError('倒角失败：所选边过短、相邻面过小或与相邻特征冲突，请减小倒角距离（当前 %s mm）') from _e") % (sel, call, cur)
    if k == "hole":
        d = max(0.5, g("d", 4.0))
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        axis = str(p.get("axis") or "z").lower()
        if axis not in ("x", "y", "z"):
            axis = "z"
        direction = -1 if g("dir", 1.0) < 0 else 1
        rot = {
            ("z", 1): "", ("z", -1): "Rot(180, 0, 0) * ",
            ("x", 1): "Rot(0, 90, 0) * ", ("x", -1): "Rot(0, -90, 0) * ",
            ("y", 1): "Rot(-90, 0, 0) * ", ("y", -1): "Rot(90, 0, 0) * ",
        }.get((axis, direction), "")
        htype = str(p.get("type") or "simple").lower()
        thr = p.get("through")
        through = (thr is True) or str(thr or "").lower() in ("yes", "true", "1", "through")
        pitch = max(0.25, g("pitch", 1.25))
        comment = ""
        if htype == "thread":
            tap = max(0.5, d - pitch)
            comment = "# 螺纹孔 M%s×%s：按底孔直径 %s mm 建模\n" % (_fmt(d), _fmt(pitch), _fmt(tap))
            d = tap
        r = d / 2.0
        if through:
            lines = ["_L = max(result.bounding_box().size) * 2 + 10"]
        else:
            lines = ["_L = %s" % _fmt(max(0.5, g("depth", 10.0)))]
        if htype == "tapered":
            ta = min(60.0, max(0.5, g("taper", 5.0)))
            lines.append("_tool = Pos(%s, %s, %s) * %sCone(%s, %s + _L * %s, _L, align=(Align.CENTER, Align.CENTER, Align.MIN))" % (
                _fmt(x), _fmt(y), _fmt(z), rot, _fmt(r), _fmt(r), _fmt(math.tan(math.radians(ta)))))
            lines.append("result = result - _tool")
            return "# 锥形孔：入口直径 %s mm，锥角 %s°，孔底向外扩大\n" % (_fmt(d), _fmt(ta)) + "\n".join(lines)
        tools = ["Pos(0, 0, -1) * Cylinder(%s, _L + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))" % _fmt(r)]
        if htype == "counterbore":
            cb_r = max(r + 0.05, g("cb_d", d * 1.6) / 2.0)
            cb_dp = max(0.2, g("cb_depth", 3.0))
            tools.append("Pos(0, 0, -1) * Cylinder(%s, %s, align=(Align.CENTER, Align.CENTER, Align.MIN))" % (
                _fmt(cb_r), _fmt(cb_dp + 1.0)))
        elif htype == "countersink":
            cs_r = max(r + 0.05, g("cs_d", d * 1.6) / 2.0)
            ang = min(170.0, max(30.0, g("cs_angle", 90.0)))
            h_cs = (cs_r - r) / math.tan(math.radians(ang / 2.0))
            if h_cs > 0.05:
                tools.append("Cone(%s, %s, %s, align=(Align.CENTER, Align.CENTER, Align.MIN))" % (
                    _fmt(r), _fmt(cs_r), _fmt(h_cs)))
        tools_src = ",\n    ".join(tools)
        lines.append("_tool = Pos(%s, %s, %s) * %sCompound(children=[\n    %s,\n])" % (
            _fmt(x), _fmt(y), _fmt(z), rot, tools_src))
        lines.append("result = result - _tool")
        return comment + "\n".join(lines)
    if k == "shell":
        t = g("t", 2.0)
        opening = str(p.get("opening") or "top").lower()
        direction = str(p.get("direction") or "inward").lower()
        outward = direction in ("outward", "out", "外", "向外")
        if outward:
            sh_err = "抽壳失败：当前实体无法按壁厚 %s mm 向外偏置（实体形状过小或存在尖角），请减小壁厚" % _fmt(t)
            lines = [
                "_bb = result.bounding_box()",
                "try:\n    _outer = offset(result, amount=%s, kind=Kind.INTERSECTION)\nexcept Exception as _e:\n    raise ValueError('%s') from _e" % (_fmt(t), sh_err),
                "if _outer is None:\n    raise ValueError('%s')" % sh_err,
                "result = _outer - result",
            ]
            if opening in ("top", "bottom", "both"):
                cap_h = t + 2.0
                if opening in ("top", "both"):
                    lines += [
                        "_cap = Pos(_bb.center().X, _bb.center().Y, _bb.max.Z + %s / 2) * Box(_bb.size.X + %s, _bb.size.Y + %s, %s)" % (
                            _fmt(cap_h), _fmt(2 * t + 2), _fmt(2 * t + 2), _fmt(cap_h)),
                        "result = result - _cap",
                    ]
                if opening in ("bottom", "both"):
                    lines += [
                        "_cap = Pos(_bb.center().X, _bb.center().Y, _bb.min.Z - %s / 2) * Box(_bb.size.X + %s, _bb.size.Y + %s, %s)" % (
                            _fmt(cap_h), _fmt(2 * t + 2), _fmt(2 * t + 2), _fmt(cap_h)),
                        "result = result - _cap",
                    ]
            elif opening == "pick":
                x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
                nrm = vec3("nrm")
                _n = ("Vector(%s, %s, %s)" % (_fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2]))) if nrm else None
                pt = "Vector(%s, %s, %s)" % (_fmt(x), _fmt(y), _fmt(z))
                if _n is None:
                    _n = "min(result.faces(), key=lambda _f: _f.distance_to(%s)).normal_at()" % pt
                lines += [
                    "_S = max(result.bounding_box().size) * 2 + 20",
                    "_pt = %s" % pt,
                    "_pn = %s" % _n,
                    "_cap = Plane(origin=_pt, z_dir=_pn) * Box(_S, _S, %s, align=(Align.CENTER, Align.CENTER, Align.MIN))" % _fmt(2 * t + 2.0),
                    "result = result - _cap",
                ]
            return "\n".join(lines)
        shell_err = "抽壳失败：当前实体无法按壁厚 %s mm 向内偏置（实体已有薄壁/柱体或形状过小），请减小壁厚" % _fmt(t)
        lines = [
            "_bb = result.bounding_box()",
            "try:\n    _inner = offset(result, amount=-%s)\nexcept Exception as _e:\n    raise ValueError('%s') from _e" % (_fmt(t), shell_err),
            "if _inner is None:\n    raise ValueError('%s')" % shell_err,
            "result = result - _inner",
        ]
        if opening in ("top", "bottom", "both"):
            cap_h = t + 8.0
            if opening in ("top", "both"):
                lines += [
                    "_cap = Pos(_bb.center().X, _bb.center().Y, _bb.max.Z - %s + %s / 2) * Box(_bb.size.X - %s, _bb.size.Y - %s, %s)" % (
                        _fmt(t + 0.5), _fmt(cap_h), _fmt(2 * t), _fmt(2 * t), _fmt(cap_h)),
                    "result = result - _cap",
                ]
            if opening in ("bottom", "both"):
                lines += [
                    "_cap = Pos(_bb.center().X, _bb.center().Y, _bb.min.Z + %s - %s / 2) * Box(_bb.size.X - %s, _bb.size.Y - %s, %s)" % (
                        _fmt(t + 0.5), _fmt(cap_h), _fmt(2 * t), _fmt(2 * t), _fmt(cap_h)),
                    "result = result - _cap",
                ]
        elif opening == "pick":
            x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
            nrm = vec3("nrm")
            _n = ("Vector(%s, %s, %s)" % (_fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2]))) if nrm else None
            pt = "Vector(%s, %s, %s)" % (_fmt(x), _fmt(y), _fmt(z))
            if _n is None:
                _n = "min(result.faces(), key=lambda _f: _f.distance_to(%s)).normal_at()" % pt
            lines += [
                "_S = max(result.bounding_box().size) * 2 + 20",
                "_pt = %s" % pt,
                "_pn = %s" % _n,
                "_cap = Plane(origin=_pt, z_dir=_pn) * Box(_S, _S, %s)" % _fmt(2 * t + 2.0),
                "result = result - _cap",
            ]
        return "\n".join(lines)
    if k == "pattern_linear":
        dx, dy, dz = g("dx", 20.0), g("dy", 0.0), g("dz", 0.0)
        n = max(2, min(60, int(g("count", 2))))
        terms = " + ".join("Pos(%s, %s, %s) * _base" % (_fmt(i * dx), _fmt(i * dy), _fmt(i * dz)) for i in range(n))
        return "_base = result\nresult = _base + %s" % terms
    if k == "pattern_circular":
        n = max(2, min(60, int(g("count", 6))))
        cx, cy = g("cx", 0.0), g("cy", 0.0)
        total = g("angle", 360.0)
        terms = []
        for i in range(n):
            ang = total * i / n
            terms.append("Pos(%s, %s, 0) * Rot(0, 0, %s) * Pos(%s, %s, 0) * _base" % (
                _fmt(cx), _fmt(cy), _fmt(ang), _fmt(-cx), _fmt(-cy)))
        return "_base = result\nresult = " + " + ".join(terms)
    if k == "mirror":
        keep_orig = str(p.get("keep_orig", "yes")).lower() not in ("no", "false", "0")
        nrm = vec3("nrm")
        if p.get("use_pick_plane") and nrm:
            x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
            pl = "Plane(origin=Vector(%s, %s, %s), z_dir=Vector(%s, %s, %s))" % (
                _fmt(x), _fmt(y), _fmt(z), _fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2]))
        else:
            plane = {"xz": "Plane.XZ", "yz": "Plane.YZ", "xy": "Plane.XY"}.get(str(p.get("plane") or "xz").lower(), "Plane.XZ")
            off = g("offset", 0.0)
            pl = plane if abs(off) < 1e-9 else "%s.offset(%s)" % (plane, _fmt(off))
        return ("_pl = %s\n_m = mirror(result, about=_pl)\nresult = result + _m if %s else _m") % (
            pl, "True" if keep_orig else "False")
    if k in ("boolean_box", "boolean_cylinder", "boolean_cone"):
        mode = str(p.get("mode") or "subtract").lower()
        if k == "boolean_box":
            tool = "_tool = Pos(%s, %s, %s) * Box(%s, %s, %s)" % (
                _fmt(g("x", 0)), _fmt(g("y", 0)), _fmt(g("z", 0)), _fmt(g("l", 20)), _fmt(g("w", 20)), _fmt(g("h", 20)))
        elif k == "boolean_cylinder":
            tool = "_tool = Pos(%s, %s, %s) * Cylinder(%s, %s, align=(Align.CENTER, Align.CENTER, Align.MIN))" % (
                _fmt(g("x", 0)), _fmt(g("y", 0)), _fmt(g("z", 0)), _fmt(g("d", 10) / 2.0), _fmt(g("h", 20)))
        else:
            tool = "_tool = Pos(%s, %s, %s) * Cone(%s, %s, %s, align=(Align.CENTER, Align.CENTER, Align.MIN))" % (
                _fmt(g("x", 0)), _fmt(g("y", 0)), _fmt(g("z", 0)), _fmt(g("d", 10) / 2.0), _fmt(g("d2", 20) / 2.0), _fmt(g("h", 20)))
        if mode in ("add", "union", "fuse"):
            op = "result = result + _tool"
        elif mode in ("intersect", "common", "intersection"):
            op = ("try:\n    _tmp = result & _tool\nexcept Exception as _e:\n    raise ValueError('布尔相交失败：实体与工具没有重叠区域') from _e\n"
                  "if _tmp is None or _tmp.volume <= 1e-6:\n    raise ValueError('布尔相交失败：实体与工具没有重叠区域')\nresult = _tmp")
        else:
            op = "result = result - _tool"
        return tool + "\n" + op
    if k in ("push_pull", "offset_face"):
        x, y, z = g("x", 0), g("y", 0), g("z", 0)
        delta = g("delta", 2.0)
        if abs(delta) < 1e-9:
            delta = 2.0
        return (
            "import math\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "if _face.geom_type != GeomType.PLANE:\n"
            "    raise ValueError('推拉面失败：请拾取平面（当前为曲面，可尝试整体偏置/加厚）')\n"
            "try:\n"
            "    _pad = extrude(_face, amount=%s if %s > 0 else -%s)\n"
            "except Exception as _e:\n"
            "    raise ValueError('推拉面失败：偏移量过大或与相邻特征冲突') from _e\n"
            "result = result + _pad if %s > 0 else result - _pad"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(abs(delta)), _fmt(delta), _fmt(abs(delta)), _fmt(delta))
    if k == "explode":
        dx = g("dx", 30.0)
        return "_solids = list(result.solids())\nresult = Compound(children=[_s.translate((%s * i, 0, 0)) for i, _s in enumerate(_solids)])" % _fmt(dx)
    if k == "merge":
        return "_solids = list(result.solids())\nif len(_solids) > 1:\n    result = _solids[0]\n    for _s in _solids[1:]:\n        result = result + _s"
    if k in ("split", "trim"):
        keep_default = "top" if k == "trim" else "both"
        keep_key = str(p.get("keep") or keep_default).lower()
        keep_expr = {"both": "Keep.BOTH", "top": "Keep.TOP", "bottom": "Keep.BOTTOM"}.get(keep_key, "Keep.BOTH")
        nrm = vec3("nrm")
        if p.get("use_pick_plane") and nrm:
            x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
            pl = "Plane(origin=Vector(%s, %s, %s), z_dir=Vector(%s, %s, %s))" % (
                _fmt(x), _fmt(y), _fmt(z), _fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2]))
        else:
            base = {"xz": "Plane.XZ", "yz": "Plane.YZ", "xy": "Plane.XY"}.get(str(p.get("plane") or "xz").lower(), "Plane.XZ")
            off = g("offset", 0.0)
            pl = base if abs(off) < 1e-9 else "%s.offset(%s)" % (base, _fmt(off))
        return (
            "_pl = %s\n"
            "try:\n"
            "    result = split(result, _pl, keep=%s)\n"
            "except Exception as _e:\n"
            "    raise ValueError('分割/修剪失败：分割面未穿过实体或未能产生有效实体') from _e\n"
            "if result is None or len(list(result.solids())) == 0:\n"
            "    raise ValueError('分割/修剪失败：所选保留方向没有保留任何实体')"
        ) % (pl, keep_expr)
    if k == "draft":
        angle = g("angle", 2.0)
        sel = str(p.get("selector") or "vertical").lower()
        dirs = {"+z": (0, 0, 1), "-z": (0, 0, -1), "+x": (1, 0, 0), "-x": (-1, 0, 0),
                "+y": (0, 1, 0), "-y": (0, -1, 0)}
        dv = dirs.get(str(p.get("dir") or "+z").lower().replace(" ", ""), (0, 0, 1))
        neutral = str(p.get("neutral") or "bottom").lower()
        if neutral not in ("bottom", "top", "mid"):
            neutral = "bottom"
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        nrm = vec3("nrm")
        lines = [
            "_dir = Vector(%s, %s, %s)" % (_fmt(dv[0]), _fmt(dv[1]), _fmt(dv[2])),
            "_bb = result.bounding_box()",
            "_proj = [Vector(_bb.min.X, _bb.min.Y, _bb.min.Z).dot(_dir), Vector(_bb.max.X, _bb.max.Y, _bb.max.Z).dot(_dir)]",
            "_lo, _hi = min(_proj), max(_proj)",
            "_pos = _lo if %r == 'bottom' else (_hi if %r == 'top' else (_lo + _hi) / 2)" % (neutral, neutral),
            "_neutral = Plane(origin=_dir * _pos, z_dir=_dir)",
            "_types = (GeomType.PLANE, GeomType.CYLINDER, GeomType.CONE)",
        ]
        if sel == "pick":
            lines += [
                "_pt = Vector(%s, %s, %s)" % (_fmt(x), _fmt(y), _fmt(z)),
                "_cand = [f for f in result.faces() if f.geom_type in _types]",
            ]
            if nrm:
                lines += [
                    "_pn = Vector(%s, %s, %s)" % (_fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2])),
                    "_cand = [f for f in _cand if abs(f.normal_at().dot(_pn)) > 0.85]",
                ]
            lines += [
                "_cand = sorted(_cand, key=lambda f: f.distance_to(_pt))",
                "if not _cand:\n    raise ValueError('拔模失败：拾取的面不支持拔模（仅支持平面、圆柱面、圆锥面）')",
                "_faces = [_cand[0]]",
            ]
        elif sel == "all":
            lines += ["_faces = [f for f in result.faces() if f.geom_type in _types]"]
        else:
            lines += [
                "_faces = [f for f in result.faces() if f.geom_type in _types and abs(f.normal_at().dot(_dir)) < 0.05]",
                "if not _faces:\n    raise ValueError('拔模失败：没有找到可拔模的侧面')",
            ]
        lines += [
            "try:\n    result = draft(_faces, _neutral, angle=%s)\n"
            "except Exception as _e:\n    raise ValueError('拔模失败：角度过大或所选面无法按该方向和中性面拔模（请减小角度或检查拾取面）') from _e" % _fmt(angle),
        ]
        return "\n".join(lines)
    if k in ("scale", "scale_body"):
        sx, sy, sz = g("sx", 1.0), g("sy", 1.0), g("sz", 1.0)
        if sx <= 0 or sy <= 0 or sz <= 0:
            raise ValueError("缩放比例必须大于 0")
        about = str(p.get("about") or "center").lower()
        c = "Vector(0, 0, 0)" if about == "origin" else "result.bounding_box().center()"
        return ("_c = %s\n"
                "try:\n    result = scale(result, by=(%s, %s, %s), about=_c)\n"
                "except Exception as _e:\n    raise ValueError('缩放失败：请检查缩放比例') from _e") % (
            c, _fmt(sx), _fmt(sy), _fmt(sz))
    if k in ("offset_body", "thicken"):
        delta = g("delta", 2.0)
        if abs(delta) < 1e-9:
            delta = 2.0
        return ("try:\n    result = offset(result, amount=%s)\n"
                "except Exception as _e:\n    raise ValueError('整体偏置失败：偏移量过大或几何不支持（负值不能超过最小壁厚/尺寸）') from _e") % _fmt(delta)
    if k == "replace_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        axis = str(p.get("axis") or "x").lower()
        if axis not in ("x", "y", "z"):
            axis = "x"
        comp = {"x": "X", "y": "Y", "z": "Z"}[axis]
        base_v = {"x": "(%s, 0, 0)", "y": "(0, %s, 0)", "z": "(0, 0, %s)"}[axis]
        coord = {"x": x, "y": y, "z": z}[axis]
        val = g("offset", coord)
        nrm = vec3("nrm")
        nline = ("_n = Vector(%s, %s, %s)" % (_fmt(nrm[0]), _fmt(nrm[1]), _fmt(nrm[2]))) if nrm else "_n = _f.normal_at()"
        w_s = "Vector" + base_v.replace("%s", _fmt(1))
        q_s = "Vector" + base_v.replace("%s", _fmt(val))
        return (
            "_pt = Vector(%s, %s, %s)\n"
            "_f = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "%s\n"
            "_sgn = 1.0 if _n.%s >= 0 else -1.0\n"
            "_w = %s * _sgn\n"
            "_q = %s\n"
            "_d = (_q - _f.center()).dot(_w)\n"
            "if _d > 1e-6:\n"
            "    if _f.geom_type != GeomType.PLANE:\n        raise ValueError('替换面失败：向外延伸时拾取面必须是平面')\n"
            "    try:\n        result = result + extrude(_f, amount=_d)\n"
            "    except Exception as _e:\n        raise ValueError('替换面延伸失败：请确认拾取面为平面') from _e\n"
            "else:\n"
            "    _S = max(result.bounding_box().size) * 2 + 100\n"
            "    _half = Plane(origin=_q, z_dir=_w) * Box(_S, _S, _S, align=(Align.CENTER, Align.CENTER, Align.MAX))\n"
            "    _r = result & _half\n"
            "    if _r is None or len(list(_r.solids())) == 0:\n        raise ValueError('替换面失败：目标平面位置使实体被完全切除')\n"
            "    result = _r"
        ) % (_fmt(x), _fmt(y), _fmt(z), nline, comp, w_s, q_s)
    if k in ("move_body", "translate"):
        dx, dy, dz = g("dx", 0.0), g("dy", 0.0), g("dz", 0.0)
        return "result = Pos(%s, %s, %s) * result" % (_fmt(dx), _fmt(dy), _fmt(dz))
    if k == "rotate_body":
        axis = str(p.get("axis") or "z").lower()
        ang = g("angle", 90.0)
        px, py, pz = g("px", 0.0), g("py", 0.0), g("pz", 0.0)
        if axis == "x":
            rot = "Rot(%s, 0, 0)" % _fmt(ang)
        elif axis == "y":
            rot = "Rot(0, %s, 0)" % _fmt(ang)
        else:
            rot = "Rot(0, 0, %s)" % _fmt(ang)
        return "result = Pos(%s, %s, %s) * %s * Pos(%s, %s, %s) * result" % (
            _fmt(px), _fmt(py), _fmt(pz), rot, _fmt(-px), _fmt(-py), _fmt(-pz))
    if k == "rib":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        L, H, W = g("length", 20.0), g("height", 10.0), g("width", 4.0)
        axis = str(p.get("axis") or "x").lower()
        mode = "result = result - _tool" if str(p.get("mode") or "add").lower() == "subtract" else "result = result + _tool"
        plane = "Plane.YZ" if axis == "y" else "Plane.XZ"
        return (
            "_rib = extrude(%s * make_face(Polyline((0, 0), (%s, 0), (0, %s), close=True)), amount=%s / 2, both=True)\n"
            "_tool = Pos(%s, %s, %s) * _rib\n%s"
        ) % (plane, _fmt(L), _fmt(H), _fmt(W), _fmt(x), _fmt(y), _fmt(z), mode)
    if k == "offset_region":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        delta = g("delta", 2.0)
        if abs(delta) < 1e-9:
            delta = 2.0
        return (
            "import math\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "_gt = _face.geom_type\n"
            "_d = %s\n"
            "if _gt == GeomType.PLANE:\n"
            "    try:\n"
            "        _pad = extrude(_face, amount=abs(_d) if _d > 0 else -abs(_d))\n"
            "    except Exception as _e:\n"
            "        raise ValueError('偏置区域失败：偏置量过大或与相邻特征冲突') from _e\n"
            "    result = result + _pad if _d > 0 else result - _pad\n"
            "elif _gt == GeomType.CYLINDER:\n"
            "    from cadlib import cylinder_params\n"
            "    _C, _A, _r = cylinder_params(_face)\n"
            "    _ax = max(range(3), key=lambda i: abs((_A.X, _A.Y, _A.Z)[i]))\n"
            "    _av = (_A.X, _A.Y, _A.Z)[_ax]\n"
            "    if abs(_av) < 0.99:\n"
            "        raise ValueError('偏置区域失败：圆柱面仅支持与坐标轴平行的完整圆柱面')\n"
            "    _A0 = _A * (1.0 if _av > 0 else -1.0)\n"
            "    _bb = _face.bounding_box()\n"
            "    _mn = (_bb.min.X, _bb.min.Y, _bb.min.Z)[_ax]\n"
            "    _mx = (_bb.max.X, _bb.max.Y, _bb.max.Z)[_ax]\n"
            "    _cc = (_C.X, _C.Y, _C.Z)[_ax]\n"
            "    _O = _C + _A0 * (_mn - _cc)\n"
            "    _h = _mx - _mn\n"
            "    if _face.area < 0.9 * 2 * math.pi * _r * _h:\n"
            "        raise ValueError('偏置区域失败：仅支持完整整圈圆柱面（部分圆柱面请用替换面或删除圆角）')\n"
            "    _fp = _face.position_at(0.5, 0.5)\n"
            "    _fn = _face.normal_at()\n"
            "    _boss = (_fp - _C).dot(_fn) > 0\n"
            "    _rb = _r + _d if _boss else _r - _d\n"
            "    if _rb <= 0.05:\n"
            "        raise ValueError('偏置区域失败：偏置后半径 ' + str(round(_rb, 2)) + ' mm 无效，请减小偏置量')\n"
            "    _pl = Plane(origin=_O, z_dir=_A0)\n"
            "    _ring = _pl * Cylinder(max(_r, _rb), _h, align=(Align.CENTER, Align.CENTER, Align.MIN)) - _pl * Cylinder(min(_r, _rb), _h, align=(Align.CENTER, Align.CENTER, Align.MIN))\n"
            "    try:\n"
            "        result = result + _ring if _d > 0 else result - _ring\n"
            "    except Exception as _e:\n"
            "        raise ValueError('偏置区域失败：圆柱面偏置后与相邻结构冲突') from _e\n"
            "else:\n"
            "    raise ValueError('偏置区域失败：请拾取平面或完整圆柱面（其他曲面请用整体偏置/加厚）')"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(delta))
    if k in ("delete_blend", "resize_blend"):
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        resize = k == "resize_blend"
        verb = "调整圆角/倒角" if resize else "删除圆角/倒角"
        lines = [
            "import math",
            "_pt = Vector(%s, %s, %s)" % (_fmt(x), _fmt(y), _fmt(z)),
            "_faces = list(result.faces())",
            "_fi = min(range(len(_faces)), key=lambda i: _faces[i].distance_to(_pt))",
            "_face = _faces[_fi]",
            "_S = max(result.bounding_box().size) * 4 + 200",
            "_BIG = Box(_S, _S, _S)",
            "_gt = _face.geom_type",
            "if _gt == GeomType.CYLINDER:",
            "    _kind = 'fillet'",
            "    from cadlib import cylinder_params",
            "    _C, _A, _r = cylinder_params(_face)",
            "    _ax = max(range(3), key=lambda i: abs((_A.X, _A.Y, _A.Z)[i]))",
            "    _av = (_A.X, _A.Y, _A.Z)[_ax]",
            "    if abs(_av) < 0.99:",
            "        raise ValueError('%s失败：仅支持与坐标轴平行的圆柱圆角面')" % verb,
            "    _A0 = _A * (1.0 if _av > 0 else -1.0)",
            "    _bb = _face.bounding_box()",
            "    _mn = (_bb.min.X, _bb.min.Y, _bb.min.Z)[_ax]",
            "    _mx = (_bb.max.X, _bb.max.Y, _bb.max.Z)[_ax]",
            "    _cc = (_C.X, _C.Y, _C.Z)[_ax]",
            "    _O = _C + _A0 * (_mn - _cc)",
            "    _h = _mx - _mn",
            "    _fc = _face.position_at(0.5, 0.5)",
            "    _fn = _face.normal_at()",
            "elif _gt == GeomType.PLANE:",
            "    _kind = 'chamfer'",
            "    _fc = _face.position_at(0.5, 0.5)",
            "    _fn = _face.normal_at()",
            "    _long = max(_face.edges(), key=lambda _e: _e.length)",
            "    _A0 = _long.tangent_at(0.5)",
            "else:",
            "    raise ValueError('%s失败：请拾取圆角面（圆柱面）或倒角面（平面）')" % verb,
            "_nb = []",
            "for _j in range(len(_faces)):",
            "    if _j == _fi:",
            "        continue",
            "    _g = _faces[_j]",
            "    _hit = False",
            "    for _e in _face.edges():",
            "        _ec = _e.center()",
            "        for _e2 in _g.edges():",
            "            if (_e2.center() - _ec).length < 1e-3:",
            "                _hit = True",
            "                break",
            "        if _hit:",
            "            break",
            "    if _hit:",
            "        _nb.append(_j)",
            "if len(_nb) < 3:",
            "    raise ValueError('%s失败：未找到与该面相邻的平面，该面不是可识别的圆角/倒角')" % verb,
            "_sides = []",
            "_ends = []",
            "for _j in _nb:",
            "    _g = _faces[_j]",
            "    if _g.geom_type != GeomType.PLANE:",
            "        raise ValueError('%s失败：相邻面不是平面，不是可识别的圆角/倒角')" % verb,
            "    _n = _g.normal_at()",
            "    if abs(_n.dot(_A0)) < 0.05:",
            "        _sides.append(_j)",
            "    elif abs(_n.dot(_A0)) > 0.95:",
            "        _ends.append(_j)",
            "if len(_sides) != 2 or len(_ends) < 1 or len(_sides) + len(_ends) != len(_nb):",
            "    raise ValueError('%s失败：拾取面相邻结构不是标准圆角/倒角（需与两个侧面及端面相邻）')" % verb,
            "_f1 = _faces[_sides[0]]",
            "_f2 = _faces[_sides[1]]",
            "_p1 = _f1.position_at(0.5, 0.5)",
            "_n1 = _f1.normal_at()",
            "_p2 = _f2.position_at(0.5, 0.5)",
            "_n2 = _f2.normal_at()",
            "_k = _n1.dot(_n2)",
            "_det = 1.0 - _k * _k",
            "if _det < 0.01:",
            "    raise ValueError('%s失败：两侧相邻面互相平行，无法恢复尖角')" % verb,
            "_d1 = _n1.dot(_fc - _p1)",
            "_d2 = _n2.dot(_fc - _p2)",
            "_Q = _fc + _n1 * ((-_d1 + _k * _d2) / _det) + _n2 * ((-_d2 + _k * _d1) / _det)",
            "_cuts = []",
            "for _j in _ends:",
            "    _g = _faces[_j]",
            "    _cuts.append((_g.position_at(0.5, 0.5), _g.normal_at()))",
            "if _kind == 'chamfer':",
            "    _sf = 1.0 if _fn.dot(_Q - _fc) >= 0 else -1.0",
            "    _cuts.append((_fc, _fn * (-_sf)))",
            "    _sl = _BIG",
            "    for _j in _sides:",
            "        _g = _faces[_j]",
            "        _pg = _g.position_at(0.5, 0.5)",
            "        _n = _g.normal_at()",
            "        _sg = 1.0 if _n.dot(_fc - _pg) >= 0 else -1.0",
            "        _cuts.append((_pg, _n * (-_sg)))",
            "else:",
            "    _sl = _BIG - Plane(origin=_C - _A0 * (_S / 2), z_dir=_A0) * Cylinder(_r, _S, align=(Align.CENTER, Align.CENTER, Align.MIN))",
            "    for _j in _sides:",
            "        _g = _faces[_j]",
            "        _pg = _g.position_at(0.5, 0.5)",
            "        _n = _g.normal_at()",
            "        _sg = 1.0 if _n.dot(_C - _pg) >= 0 else -1.0",
            "        _cuts.append((_pg, _n * (-_sg)))",
            "        _sc = 1.0 if _n.dot(_Q - _C) >= 0 else -1.0",
            "        _cuts.append((_C, _n * (-_sc)))",
            "for _o, _w in _cuts:",
            "    _hp = Plane(origin=_o, z_dir=_w) * Box(_S, _S, _S, align=(Align.CENTER, Align.CENTER, Align.MAX))",
            "    try:",
            "        _sl = _sl & _hp",
            "    except Exception as _e:",
            "        raise ValueError('%s失败：无法构造恢复尖角所需的区域') from _e" % verb,
            "    if _sl is None or _sl.volume <= 1e-6:",
            "        raise ValueError('%s失败：未能识别该圆角/倒角周围的结构')" % verb,
            "try:",
            "    _inside = result.is_inside(_sl.center())",
            "except Exception:",
            "    _inside = False",
            "try:",
            "    result = result - _sl if _inside else result + _sl",
            "except Exception as _e:",
            "    raise ValueError('%s失败：恢复尖角的布尔运算失败') from _e" % verb,
            "try:",
            "    result = result.clean()",
            "except Exception:",
            "    pass",
        ]
        if resize:
            new_r = max(0.05, g("r", g("radius", 2.0)))
            l1 = max(0.05, g("length", 2.0))
            l2 = max(0.0, g("length2", 0.0))
            lines += [
                "_edges = []",
                "for _e in result.edges():",
                "    _vs = _e.vertices()",
                "    if len(_vs) < 2:",
                "        continue",
                "    _ok = True",
                "    for _v in _vs:",
                "        _vp = Vector(_v.X, _v.Y, _v.Z)",
                "        if abs(_n1.dot(_vp - _p1)) > 1e-3 or abs(_n2.dot(_vp - _p2)) > 1e-3:",
                "            _ok = False",
                "            break",
                "    if _ok:",
                "        _edges.append(_e)",
                "if not _edges:",
                "    raise ValueError('调整圆角/倒角失败：恢复尖角后未找到对应的棱边')",
                "if _kind == 'fillet':",
                "    try:",
                "        result = fillet(_edges, radius=%s)" % _fmt(new_r),
                "    except Exception as _e:",
                "        raise ValueError('调整圆角失败：新半径 %s mm 过大或与相邻特征冲突，请减小半径') from _e" % _fmt(new_r),
                "else:",
                "    try:",
            ]
            if l2 > 0.01 and abs(l2 - l1) > 1e-6:
                lines += [
                    "        result = chamfer(_edges, length=%s, length2=%s)" % (_fmt(l1), _fmt(l2)),
                    "    except Exception as _e:",
                    "        raise ValueError('调整倒角失败：倒角尺寸 %s/%s mm 过大或不支持非对称倒角，请调整尺寸') from _e" % (_fmt(l1), _fmt(l2)),
                ]
            else:
                lines += [
                    "        result = chamfer(_edges, length=%s)" % _fmt(l1),
                    "    except Exception as _e:",
                    "        raise ValueError('调整倒角失败：新倒角尺寸 %s mm 过大或与相邻特征冲突，请减小尺寸') from _e" % _fmt(l1),
                ]
        return "\n".join(lines)
    if k == "rotate_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        axis = str(p.get("axis") or "y").lower()
        if axis not in ("x", "y", "z"):
            axis = "y"
        ev = {"x": "Vector(1, 0, 0)", "y": "Vector(0, 1, 0)", "z": "Vector(0, 0, 1)"}[axis]
        ang = g("angle", 10.0)
        return (
            "import math\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "if _face.geom_type != GeomType.PLANE:\n"
            "    raise ValueError('旋转面失败：请拾取平面（倾斜平面）')\n"
            "_n0 = _face.normal_at()\n"
            "_fc = _face.position_at(0.5, 0.5)\n"
            "_e = %s\n"
            "_ang = math.radians(%s)\n"
            "_cs = math.cos(_ang)\n"
            "_sn = math.sin(_ang)\n"
            "_R = lambda v: v * _cs + _e.cross(v) * _sn + _e * (_e.dot(v) * (1.0 - _cs))\n"
            "_piv = _pt - _n0 * _n0.dot(_pt - _fc)\n"
            "_n1 = _R(_n0)\n"
            "_p1 = _piv + _R(_fc - _piv)\n"
            "_bb = result.bounding_box()\n"
            "_w = _n1 if _n1.dot(_bb.center() - _p1) < 0 else _n1 * -1.0\n"
            "_S = max(_bb.size) * 2 + 100\n"
            "_half = Plane(origin=_p1, z_dir=_w) * Box(_S, _S, _S, align=(Align.CENTER, Align.CENTER, Align.MAX))\n"
            "try:\n"
            "    _base = result & _half\n"
            "except Exception:\n"
            "    _base = None\n"
            "if _base is None or _base.volume <= 1e-6:\n"
            "    raise ValueError('旋转面失败：旋转角度过大，实体被完全切除')\n"
            "_den = _n1.dot(_n0)\n"
            "_ext = None\n"
            "if abs(_den) > 0.05:\n"
            "    _fb = _face.bounding_box()\n"
            "    _H = max(_n1.dot(_p1 - Vector(_qx, _qy, _qz)) for _qx in (_fb.min.X, _fb.max.X) for _qy in (_fb.min.Y, _fb.max.Y) for _qz in (_fb.min.Z, _fb.max.Z)) / _den\n"
            "    if _H > 0.01:\n"
            "        try:\n"
            "            _ext = extrude(_face, amount=_H) & _half\n"
            "        except Exception:\n"
            "            _ext = None\n"
            "if _ext is not None and _ext.volume > 1e-6:\n"
            "    try:\n"
            "        result = _base + _ext\n"
            "    except Exception as _e:\n"
            "        raise ValueError('旋转面失败：旋转后的延伸区域无法与原实体合并') from _e\n"
            "else:\n"
            "    result = _base"
        ) % (_fmt(x), _fmt(y), _fmt(z), ev, _fmt(ang))
    if k == "delete_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        return (
            "from cadlib import delete_faces\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "try:\n"
            "    _tmp = delete_faces(result, [_face])\n"
            "except Exception:\n"
            "    _tmp = None\n"
            "if _tmp is None:\n"
            "    raise ValueError('删除面失败：该面无法自动愈合（支持通孔/盲孔/凸台/圆角/倒角等规则特征，其它曲面请改用其它编辑方式）')\n"
            "result = _tmp"
        ) % (_fmt(x), _fmt(y), _fmt(z))
    if k == "simplify_body":
        mh = max(0.0, g("max_hole_d", 10.0))
        mb = max(0.0, g("max_blend_r", 3.0))
        if mh <= 0 and mb <= 0:
            raise ValueError("简化体失败：请设置最大孔径或最大圆角半径（大于 0）")
        return (
            "from cadlib import remove_features\n"
            "try:\n"
            "    _tmp, _n = remove_features(result, max_hole_d=%s, max_blend_r=%s)\n"
            "except Exception as _e:\n"
            "    raise ValueError('简化体失败：特征移除过程中出错') from _e\n"
            "if _n <= 0:\n"
            "    raise ValueError('简化体失败：未找到符合条件（孔径≤%s mm、圆角半径≤%s mm）的孔、凸台或圆角')\n"
            "result = _tmp"
        ) % (_fmt(mh), _fmt(mb), _fmt(mh), _fmt(mb))
    if k == "pattern_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        mode = str(p.get("mode") or "linear").lower()
        if mode not in ("linear", "circular", "mirror"):
            mode = "linear"
        n = max(2, min(60, int(g("count", 2))))
        head = (
            "import math\n"
            "from cadlib import cylinder_params\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "if _face.geom_type != GeomType.CYLINDER:\n"
            "    raise ValueError('阵列面失败：请拾取圆柱孔或圆柱凸台的侧面')\n"
            "_C, _A, _r = cylinder_params(_face)\n"
            "_ax = max(range(3), key=lambda i: abs((_A.X, _A.Y, _A.Z)[i]))\n"
            "_av = (_A.X, _A.Y, _A.Z)[_ax]\n"
            "if abs(_av) < 0.99:\n"
            "    raise ValueError('阵列面失败：仅支持与坐标轴平行的圆柱孔或凸台')\n"
            "_A0 = _A * (1.0 if _av > 0 else -1.0)\n"
            "_bb = _face.bounding_box()\n"
            "_mn = (_bb.min.X, _bb.min.Y, _bb.min.Z)[_ax]\n"
            "_mx = (_bb.max.X, _bb.max.Y, _bb.max.Z)[_ax]\n"
            "_cc = (_C.X, _C.Y, _C.Z)[_ax]\n"
            "_O = _C + _A0 * (_mn - _cc)\n"
            "_h = _mx - _mn\n"
            "if _h < 0.05 or _face.area < 0.9 * 2 * math.pi * _r * _h:\n"
            "    raise ValueError('阵列面失败：仅支持完整整圈的圆柱面（圆角等部分圆柱面不支持）')\n"
            "_boss = (_face.position_at(0.5, 0.5) - _C).dot(_face.normal_at()) > 0\n"
            "if _boss:\n"
            "    _tool = Plane(origin=_O, z_dir=_A0) * Cylinder(_r, _h, align=(Align.CENTER, Align.CENTER, Align.MIN))\n"
            "else:\n"
            "    _e0 = 0.0 if result.is_inside(_O - _A0 * 0.5) else 1.5\n"
            "    _e1 = 0.0 if result.is_inside(_O + _A0 * (_h + 0.5)) else 1.5\n"
            "    _tool = Plane(origin=_O - _A0 * _e0, z_dir=_A0) * Cylinder(_r, _h + _e0 + _e1, align=(Align.CENTER, Align.CENTER, Align.MIN))\n"
        ) % (_fmt(x), _fmt(y), _fmt(z))
        if mode == "linear":
            dx, dy, dz = g("dx", 20.0), g("dy", 0.0), g("dz", 0.0)
            if max(abs(dx), abs(dy), abs(dz)) < 1e-6:
                raise ValueError("阵列面失败：阵列间距不能为 0")
            body = (
                "_copies = [Pos(%s * _i, %s * _i, %s * _i) * _tool for _i in range(1, %d)]\n"
                % (_fmt(dx), _fmt(dy), _fmt(dz), n)
            )
        elif mode == "circular":
            axis = str(p.get("axis") or "z").lower()
            if axis not in ("x", "y", "z"):
                axis = "z"
            cx, cy, cz = g("cx", 0.0), g("cy", 0.0), g("cz", 0.0)
            total = g("angle", 360.0)
            if abs(total) < 1e-6:
                raise ValueError("阵列面失败：环形阵列角度不能为 0")
            ang = "%s * _i / %d" % (_fmt(total), n)
            rot = {"x": "Rot(%s, 0, 0)" % ang, "y": "Rot(0, %s, 0)" % ang, "z": "Rot(0, 0, %s)" % ang}[axis]
            body = (
                "_copies = [Pos(%s, %s, %s) * %s * Pos(%s, %s, %s) * _tool for _i in range(1, %d)]\n"
                % (_fmt(cx), _fmt(cy), _fmt(cz), rot, _fmt(-cx), _fmt(-cy), _fmt(-cz), n)
            )
        else:
            plane = str(p.get("plane") or "yz").lower()
            off = g("offset", 0.0)
            o = {"xy": (0.0, 0.0, off), "xz": (0.0, off, 0.0), "yz": (off, 0.0, 0.0)}.get(plane, (off, 0.0, 0.0))
            zd = {"xy": (0, 0, 1), "xz": (0, 1, 0), "yz": (1, 0, 0)}.get(plane, (1, 0, 0))
            body = (
                "_pl = Plane(origin=Vector(%s, %s, %s), z_dir=Vector(%d, %d, %d))\n"
                "_copies = [mirror(_tool, about=_pl)]\n"
                % (_fmt(o[0]), _fmt(o[1]), _fmt(o[2]), zd[0], zd[1], zd[2])
            )
        tail = (
            "_nsol = len(result.solids())\n"
            "try:\n"
            "    for _c in _copies:\n"
            "        if _boss:\n"
            "            result = result + _c\n"
            "        else:\n"
            "            result = result - _c\n"
            "except Exception as _e:\n"
            "    raise ValueError('阵列面失败：复制特征与原实体合并/切除失败（间距过小或与相邻结构冲突）') from _e\n"
            "if _boss and len(result.solids()) > _nsol:\n"
            "    raise ValueError('阵列面失败：复制的凸台未与原实体接触（请检查间距或方向）')"
        )
        return head + body + tail
    if k == "move_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        dx, dy, dz = g("dx", 0.0), g("dy", 0.0), g("dz", 0.0)
        return (
            "from cadlib import move_face_by_vector\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_v = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "result = move_face_by_vector(result, _face, _v)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(dx), _fmt(dy), _fmt(dz))
    if k == "move_edge":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        dx, dy, dz = g("dx", 0.0), g("dy", 0.0), g("dz", 0.0)
        return (
            "from cadlib import move_edge_by_vector\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_v = Vector(%s, %s, %s)\n"
            "_edge = min(result.edges(), key=lambda _e: (_e.center() - _pt).length)\n"
            "result = move_edge_by_vector(result, _edge, _v)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(dx), _fmt(dy), _fmt(dz))
    if k == "offset_edge":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        dist = g("distance", 2.0)
        return (
            "from cadlib import offset_edge_by_distance\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_edge = min(result.edges(), key=lambda _e: (_e.center() - _pt).length)\n"
            "result = offset_edge_by_distance(result, _edge, %s)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(dist))
    if k == "variable_fillet":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        r1 = g("r1", 1.0)
        r2 = g("r2", 4.0)
        return (
            "from cadlib import variable_fillet_edges\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_edge = min(result.edges(), key=lambda _e: (_e.center() - _pt).length)\n"
            "result = variable_fillet_edges(result, [_edge], %s, %s)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(r1), _fmt(r2))
    if k == "blend_faces":
        x1, y1, z1 = g("x1", 0.0), g("y1", 0.0), g("z1", 0.0)
        x2, y2, z2 = g("x2", 0.0), g("y2", 0.0), g("z2", 0.0)
        r = g("radius", 2.0)
        return (
            "from cadlib import blend_faces_by_points\n"
            "_p1 = Vector(%s, %s, %s)\n"
            "_p2 = Vector(%s, %s, %s)\n"
            "result = blend_faces_by_points(result, _p1, _p2, %s)"
        ) % (_fmt(x1), _fmt(y1), _fmt(z1), _fmt(x2), _fmt(y2), _fmt(z2), _fmt(r))
    if k == "loft_faces":
        x1, y1, z1 = g("x1", 0.0), g("y1", 0.0), g("z1", 0.0)
        x2, y2, z2 = g("x2", 0.0), g("y2", 0.0), g("z2", 0.0)
        ruled = str(p.get("ruled")).strip().lower() in ("1", "true", "yes", "on")
        mode = str(p.get("mode") or "add").lower()
        if mode not in ("add", "subtract"):
            mode = "add"
        return (
            "from cadlib import loft_between_faces\n"
            "_p1 = Vector(%s, %s, %s)\n"
            "_p2 = Vector(%s, %s, %s)\n"
            "result = loft_between_faces(result, _p1, _p2, ruled=%s, mode=%r)"
        ) % (_fmt(x1), _fmt(y1), _fmt(z1), _fmt(x2), _fmt(y2), _fmt(z2), "True" if ruled else "False", mode)
    if k == "sweep_along":
        x1, y1, z1 = g("x1", 0.0), g("y1", 0.0), g("z1", 0.0)
        x2, y2, z2 = g("x2", 0.0), g("y2", 0.0), g("z2", 0.0)
        mode = str(p.get("mode") or "add").lower()
        if mode not in ("add", "subtract"):
            mode = "add"
        sc = g("scale", 1.0)
        if sc <= 0:
            raise ValueError("沿边扫掠失败：末端缩放比例必须大于 0")
        return (
            "from cadlib import sweep_along_edge\n"
            "_p1 = Vector(%s, %s, %s)\n"
            "_p2 = Vector(%s, %s, %s)\n"
            "result = sweep_along_edge(result, _p1, _p2, mode=%r, end_scale=%s)"
        ) % (_fmt(x1), _fmt(y1), _fmt(z1), _fmt(x2), _fmt(y2), _fmt(z2), mode, _fmt(sc))
    if k == "thicken_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        d = g("depth", 2.0)
        if abs(d) < 1e-9:
            raise ValueError("曲面加厚失败：厚度不能为 0")
        mode = str(p.get("mode") or "add").lower()
        if mode not in ("add", "subtract"):
            mode = "add"
        return (
            "from cadlib import thicken_face\n"
            "_pt = Vector(%s, %s, %s)\n"
            "result = thicken_face(result, _pt, %s, mode=%r)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(d), mode)
    if k == "copy_face":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        dx, dy, dz = g("dx", 0.0), g("dy", 0.0), g("dz", 0.0)
        t = g("thickness", g("t", 5.0)) if "thickness" in p or "t" in p else 5.0
        mode = str(p.get("mode") or "add").lower()
        if mode not in ("add", "subtract"):
            mode = "add"
        return (
            "from cadlib import copy_face_move\n"
            "_pt = Vector(%s, %s, %s)\n"
            "_face = min(result.faces(), key=lambda _f: _f.distance_to(_pt))\n"
            "result = copy_face_move(result, _face, %s, %s, %s, %s, %r)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(dx), _fmt(dy), _fmt(dz), _fmt(t), mode)
    if k == "sheet_flange":
        x, y, z = g("x", 0.0), g("y", 0.0), g("z", 0.0)
        L = g("length", 20.0)
        ang = g("angle", 90.0)
        t = g("thickness", g("t", 0.0)) if "thickness" in p or "t" in p else 0.0
        return (
            "from cadlib import sheet_flange\n"
            "_pt = Vector(%s, %s, %s)\n"
            "result = sheet_flange(result, _pt, %s, %s, %s)"
        ) % (_fmt(x), _fmt(y), _fmt(z), _fmt(L), _fmt(ang), _fmt(t))
    if k == "clean":
        return "try:\n    result = result.clean()\nexcept Exception:\n    pass"
    raise ValueError("不支持的特征类型：%s" % kind)


def insert_feature(code: str, after_line: int, kind: str, params: dict | None = None) -> str:
    snippet = op_snippet(kind, params)
    return insert_lines_after(code, after_line, snippet)


def append_feature(code: str, kind: str, params: dict | None = None) -> str:
    return append_lines(code, op_snippet(kind, params))


def reorder_feature(code: str, line: int, direction: str) -> str:
    """与相邻可编辑特征交换位置；交换前做变量依赖检查（使用后定义/被使用检查）。"""
    src = code or ""
    tree = ast.parse(src)
    feats = [f for f in parse_features(src) if not f["suppressed"] and f["is_feature"]]
    pos = next((i for i, f in enumerate(feats) if f["line"] == line), None)
    if pos is None:
        raise ValueError("未找到该特征或特征不可重排")
    j = pos - 1 if direction == "up" else pos + 1
    if j < 0 or j >= len(feats):
        raise ValueError("已经到边界，无法继续移动")
    stmts = [s for s in tree.body if s.lineno == feats[pos]["line"] or s.lineno == feats[j]["line"]]
    if len(stmts) != 2:
        raise ValueError("无法定位相邻语句")
    a, b = (stmts[0], stmts[1]) if stmts[0].lineno < stmts[1].lineno else (stmts[1], stmts[0])
    a_use, a_def = _names_used(a), _names_store(a)
    b_use, b_def = _names_used(b), _names_store(b)
    # 交换后 b 在 a 前：若 a 使用 b 定义的变量，或 b 使用 a 定义的变量且该变量在 a 前未定义，则冲突
    if b_use & a_def:
        raise ValueError("不能交换：前一个特征依赖后一个特征的输出（%s）" % "、".join(sorted(b_use & a_def)))
    if a_use & b_def:
        # 检查 b 定义的变量在 a 之前是否已经存在
        before_lines = "\n".join(src.splitlines()[:a.lineno - 1])
        try:
            pre = ast.parse(before_lines)
            pre_def = set()
            for s in pre.body:
                pre_def |= _names_store(s)
        except SyntaxError:
            pre_def = set()
        if not (a_use & b_def) <= pre_def:
            raise ValueError("不能交换：后一个特征覆盖了前一个特征依赖的变量（%s）" % "、".join(sorted((a_use & b_def) - pre_def)))
    lines = src.splitlines(keepends=True)
    # 确保两条语句之间只有空行/注释，否则保守拒绝
    between = "".join(lines[a.end_lineno:b.lineno - 1]).strip()
    if between:
        raise ValueError("两个特征之间还有其它语句，无法直接交换")
    seg_a = "".join(lines[a.lineno - 1:a.end_lineno])
    seg_b = "".join(lines[b.lineno - 1:b.end_lineno])
    mid = "".join(lines[a.end_lineno:b.lineno - 1])
    out = "".join(lines[:a.lineno - 1]) + seg_b + mid + seg_a + "".join(lines[b.end_lineno:])
    ast.parse(out)
    return out


# ─────────────────────────── 变量表 / 表达式 ───────────────────────────

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_ALLOWED_FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt, "radians": math.radians,
                  "degrees": math.degrees, "ceil": math.ceil, "floor": math.floor, "fabs": math.fabs, "abs": abs,
                  "min": min, "max": max, "round": round}


def _safe_eval(node, names: dict):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id in names and isinstance(names[node.id], (int, float)):
            return float(names[node.id])
        raise ValueError("未知变量：%s" % node.id)
    if isinstance(node, ast.UnaryOp):
        v = _safe_eval(node.operand, names)
        if isinstance(node.op, ast.USub):
            return -v
        if isinstance(node.op, ast.UAdd):
            return v
        raise ValueError("不支持的运算符")
    if isinstance(node, ast.BinOp):
        a, b = _safe_eval(node.left, names), _safe_eval(node.right, names)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
        if isinstance(node.op, ast.FloorDiv):
            return a // b
        if isinstance(node.op, ast.Mod):
            return a % b
        if isinstance(node.op, ast.Pow):
            return a ** b
        raise ValueError("不支持的运算符")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS:
        args = [_safe_eval(a, names) for a in node.args]
        return float(_ALLOWED_FUNCS[node.func.id](*args))
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math":
        fn = _ALLOWED_FUNCS.get(node.attr)
        if fn:
            # math.xxx 在 Call 分支处理
            raise ValueError("请直接写 %s() 或 math.%s()" % (node.attr, node.attr))
    raise ValueError("表达式只支持数字、已定义变量与 + - * / ** sqrt/sin/cos 等")


def _safe_eval_math(node, names: dict):
    """支持 math.xxx(...) 形式。"""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
            and node.func.value.id == "math" and node.func.attr in _ALLOWED_FUNCS:
        args = [_safe_eval_math(a, names) for a in node.args]
        return float(_ALLOWED_FUNCS[node.func.attr](*args))
    if isinstance(node, ast.Expression):
        return _safe_eval_math(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id in names and isinstance(names[node.id], (int, float)):
            return float(names[node.id])
        raise ValueError("未知变量：%s" % node.id)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _safe_eval_math(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _safe_eval_math(node.left, names), _safe_eval_math(node.right, names)
        ops = {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b, ast.Div: a / b, ast.FloorDiv: a // b,
               ast.Mod: a % b, ast.Pow: a ** b}
        for t, v in ops.items():
            if isinstance(node.op, t):
                return v
        raise ValueError("不支持的运算符")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS:
        args = [_safe_eval_math(a, names) for a in node.args]
        return float(_ALLOWED_FUNCS[node.func.id](*args))
    raise ValueError("表达式只支持数字、已定义变量与 + - * / ** sqrt/sin/cos 等")


def variables(code: str) -> list[dict]:
    """变量表：顶层赋值（含表达式），返回 name/expr/value/line/unit/label。"""
    src = code or ""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    names: dict[str, float] = {}
    lines = src.splitlines()
    out = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name) or stmt.value is None:
                continue
            nm = targets[0].id
            expr = ast.get_source_segment(src, stmt.value) or ""
            line_txt = lines[stmt.lineno - 1]
            m = re.search(r"#[ \t]*(.*)$", line_txt)
            comment = (m.group(1).strip() if m else "")
            try:
                val = _safe_eval_math(ast.Expression(stmt.value), names)
            except Exception:  # noqa: BLE001
                val = None
            if val is not None:
                names[nm] = val
            out.append({"name": nm, "expr": expr, "value": val, "line": stmt.lineno, "label": comment,
                        "is_const": val is not None})
    return out


def set_variable(code: str, name: str, expr: str) -> tuple[str, float]:
    """修改变量赋值：expr 可为表达式，按当前变量表求值并替换整行 RHS，保留注释。"""
    src = code or ""
    tree = ast.parse(src)
    name = (name or "").strip()
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        raise ValueError("变量名不合法")
    names = {v["name"]: v["value"] for v in variables(src) if v["value"] is not None}
    try:
        node = ast.parse(expr, mode="eval")
        val = _safe_eval_math(node, names)
    except SyntaxError as e:
        raise ValueError("表达式语法错误：%s" % e.msg)
    if not math.isfinite(val) or abs(val) > 1e7:
        raise ValueError("表达式结果超出允许范围")
    lines = src.splitlines(keepends=True)
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name) and targets[0].id == name:
                line_txt = lines[stmt.lineno - 1]
                nl = "\r\n" if line_txt.endswith("\r\n") else ("\n" if line_txt.endswith("\n") else "")
                body = line_txt.rstrip("\r\n")
                m = re.search(r"#.*$", body)
                comment = ("  " + m.group(0)) if m else ""
                lhs = body[:body.index("=") + 1]
                # 去掉旧的行尾注释再拼新值
                indent = lhs[:len(lhs) - len(lhs.lstrip())]
                new_body = "%s%s = %s%s" % (indent, name, ("%.4f" % val).rstrip("0").rstrip("."), comment)
                lines[stmt.lineno - 1] = new_body + nl
                return "".join(lines), val
    raise ValueError("未找到变量：%s" % name)


def error_line(err: str) -> int | None:
    if not err:
        return None
    m = re.search(r"line (\d+)", str(err))
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def locate_error(code: str, err: str) -> dict:
    """把运行错误定位到最近的顶层特征。"""
    ln = error_line(err)
    if ln is None:
        return {"error_line": None, "feature": None}
    feats = parse_features(code)
    best = None
    for f in feats:
        if f["line"] <= ln:
            best = f
    return {"error_line": ln, "feature": {"line": best["line"], "call": best.get("call", ""),
                                         "text": (best.get("text") or "")[:120]} if best else None}
