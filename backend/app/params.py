"""脚本顶层常量参数解析 / 改写（识别顶层的数字常量赋值，支持大小写变量名）。

识别形如::

    L = 120.0          # 长（X）
    WALL = 2.5         # 壁厚 (mm)

的顶层赋值语句（顶格、全大写/下划线开头、值为数字字面量），
转成前端可渲染的参数表单；应用修改时只替换数字本身，保留注释与排版。
"""
from __future__ import annotations

import math
import re

_LINE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_]{0,39})[ \t]*=[ \t]*(.+?)[ \t]*(?:#[ \t]*(.*))?$")
# 顶层常见临时变量名不作为参数暴露
_NOT_PARAM = {"result", "part", "model", "shape", "solid", "body", "out", "obj", "res", "tmp", "a", "b", "c", "x", "y", "z"}
_NUM_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_SKIP_PREFIX = ("from ", "import ", "def ", "class ", "for ", "if ", "while ", "with ", "try", "return", "print", "assert", "#")
_MAX_VAL = 1e6


def _parse_value(raw: str):
    s = raw.strip()
    if not _NUM_RE.match(s):
        return None
    if "." in s or "e" in s or "E" in s:
        try:
            v = float(s)
        except ValueError:
            return None
        kind = "float"
    else:
        try:
            v = int(s)
        except ValueError:
            return None
        kind = "int"
    if not math.isfinite(float(v)):
        return None
    return v, kind


def _label_unit(name: str, comment: str, kind: str, value):
    c = (comment or "").strip()
    label = c
    unit = ""
    m = re.search(r"[（(]\s*(mm|cm|°|度|deg|个|层|格|s|ms|%)?\s*[)）]\s*$", label)
    if m:
        if m.group(1):
            unit = m.group(1)
            if unit == "度":
                unit = "°"
            elif unit == "deg":
                unit = "°"
        label = label[: m.start()].strip()
    if not unit:
        if "°" in c or "角" in c or "deg" in c.lower():
            unit = "°"
        elif kind == "int" and any(k in c for k in ("数", "层", "格", "个", "列", "行", "孔数")):
            unit = ""
        else:
            unit = "mm"
    if not label:
        label = name.replace("_", " ").title()
    return label, unit


def parse_params(code: str) -> list[dict]:
    """解析脚本顶层数字常量，返回 [{name,label,value,kind,unit,min,max,step,line}]。"""
    out: list[dict] = []
    seen = set()
    for idx, line in enumerate((code or "").splitlines()):
        if not line or line[0].isspace():
            continue
        if line.startswith(_SKIP_PREFIX):
            continue
        m = _LINE_RE.match(line.rstrip())
        if not m:
            continue
        name, raw, comment = m.group(1), m.group(2), m.group(3) or ""
        if name in seen or name in _NOT_PARAM or name.startswith("_"):
            continue
        pv = _parse_value(raw)
        if not pv:
            continue
        value, kind = pv
        # 值为 0/1 且名字像开关时不作为尺寸参数
        if name.endswith(("_ENABLE", "_FLAG", "_ON")):
            continue
        seen.add(name)
        label, unit = _label_unit(name, comment, kind, value)
        fv = float(value)
        if kind == "int":
            step = 1
        else:
            dec = len(raw.split(".")[1]) if "." in raw and "e" not in raw.lower() else 1
            step = round(10 ** (-max(dec - 1, 0)), 3) if dec > 1 else (0.5 if unit != "°" else 1)
            if step <= 0:
                step = 0.1
        if value > 0:
            mn, mx = max(round(fv * 0.05, 3), step), round(fv * 5.0, 3)
            if mn >= fv:
                mn = 0.0
            if mx <= fv:
                mx = round(fv * 10 + 10, 3)
        else:
            mn, mx = -10000.0, 10000.0
        out.append({
            "name": name,
            "label": label,
            "value": value,
            "kind": kind,
            "unit": unit,
            "min": mn,
            "max": mx,
            "step": step,
            "line": idx,
        })
    return out


def _fmt(value, kind: str) -> str:
    if kind == "int" and float(value).is_integer():
        return str(int(round(float(value))))
    s = repr(round(float(value), 4))
    if "e" in s or "E" in s:
        s = f"{float(value):.3f}"
    return s


def apply_params(code: str, changes: dict, schema: list[dict] | None = None) -> tuple[str, list[str], list[dict]]:
    """把 changes 中的参数写回脚本。返回 (新代码, 已应用参数名列表, 被拒绝的列表[{name,reason}])。"""
    schema = schema if schema is not None else parse_params(code)
    by_name = {p["name"]: p for p in schema}
    lines = (code or "").splitlines()
    applied: list[str] = []
    rejected: list[dict] = []
    for name, raw in (changes or {}).items():
        p = by_name.get(name)
        if not p:
            rejected.append({"name": name, "reason": "脚本中不存在该参数"})
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            rejected.append({"name": name, "reason": "不是数字"})
            continue
        if not math.isfinite(val) or abs(val) > _MAX_VAL:
            rejected.append({"name": name, "reason": "数值超出范围"})
            continue
        if p["kind"] == "int":
            val = int(round(val))
        else:
            val = round(val, 4)
        if abs(float(val) - float(p["value"])) < 1e-12:
            continue
        idx = p.get("line")
        if idx is None or idx < 0 or idx >= len(lines):
            rejected.append({"name": name, "reason": "行号失效"})
            continue
        old = lines[idx]
        m = _LINE_RE.match(old.rstrip())
        if not m or m.group(1) != name:
            rejected.append({"name": name, "reason": "脚本已变化，请刷新参数"})
            continue
        comment = m.group(3)
        new_line = f"{name} = {_fmt(val, p['kind'])}"
        if comment is not None:
            new_line += f"          # {comment}"
        lines[idx] = new_line
        applied.append(name)
    new_code = "\n".join(lines)
    if (code or "").endswith("\n") and not new_code.endswith("\n"):
        new_code += "\n"
    return new_code, applied, rejected
