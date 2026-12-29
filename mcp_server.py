#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Owl-cad MCP Server（Model Context Protocol，stdio 传输，仅依赖 Python 标准库）。

把 Owl-cad 的参数化建模、校核计算、成本分析、报价导出等能力暴露为 MCP 工具，
让 Claude Desktop / Claude Code / 其他 MCP 客户端直接调用。

环境变量：
  OWLCAD_BASE      服务地址，默认 http://127.0.0.1:3402
  OWLCAD_TOKEN     API Token（在 Owl-cad 首页「API Token」里生成）；留空则用账号密码登录
  OWLCAD_USERNAME  登录用户名，默认 admin
  OWLCAD_PASSWORD  登录密码，默认 admin123
  OWLCAD_INSECURE  设为 1 时跳过 HTTPS 证书校验（自签名证书环境）
  OWLCAD_TIMEOUT   单次请求超时秒数，默认 120

配置示例（Claude Code）：
  claude mcp add owl-cad -e OWLCAD_BASE=https://<host>:3402 -e OWLCAD_TOKEN=<token> \
      -- python /path/to/owl-cad/mcp_server.py

自检：python mcp_server.py --selftest   （列出工具并调用 list_projects）
"""
from __future__ import annotations

import base64
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

SERVER_NAME = "owl-cad"
SERVER_VERSION = "1.5.0"
PROTOCOL_VERSION = "2024-11-05"


# ─────────────────────────── HTTP 客户端 ───────────────────────────

class OwlError(Exception):
    pass


class OwlClient:
    def __init__(self) -> None:
        self.base = os.environ.get("OWLCAD_BASE", "http://127.0.0.1:3402").rstrip("/")
        self.token = os.environ.get("OWLCAD_TOKEN", "").strip()
        self.username = os.environ.get("OWLCAD_USERNAME", "admin")
        self.password = os.environ.get("OWLCAD_PASSWORD", "admin123")
        self.timeout = float(os.environ.get("OWLCAD_TIMEOUT", "120") or 120)
        self._ssl = None
        if os.environ.get("OWLCAD_INSECURE", "") == "1":
            self._ssl = ssl._create_unverified_context()

    def _opener(self) -> urllib.request.OpenerDirector:
        handlers = [urllib.request.ProxyHandler({})]
        if self.base.startswith("https://"):
            handlers.append(urllib.request.HTTPSHandler(context=self._ssl or ssl.create_default_context()))
        return urllib.request.build_opener(*handlers)

    def login(self) -> str:
        data = self._raw("POST", "/api/auth/login", {"username": self.username, "password": self.password}, auth=False)
        tok = (data or {}).get("token") or ""
        if not tok:
            raise OwlError("登录失败：响应中没有 token")
        self.token = tok
        return tok

    def _raw(self, method: str, path: str, body=None, auth: bool = True, timeout: float | None = None,
             query: dict | None = None, allow_retry: bool = True) -> object:
        url = self.base + path
        if query:
            qs = urllib.parse.urlencode({k: v for k, v in query.items() if v is not None and v != ""})
            if qs:
                url += ("&" if "?" in url else "?") + qs
        headers = {"Accept": "application/json, */*", "User-Agent": "Owl-cad-MCP/%s" % SERVER_VERSION}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            if not self.token:
                self.login()
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener().open(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read()
                ct = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            raw = e.read()
            detail = ""
            try:
                j = json.loads(raw.decode("utf-8", "replace"))
                detail = j.get("detail") if isinstance(j, dict) else ""
                if not isinstance(detail, str):
                    detail = json.dumps(detail, ensure_ascii=False)
            except Exception:
                detail = raw.decode("utf-8", "replace")[:300]
            if e.code == 401 and auth and allow_retry and not os.environ.get("OWLCAD_TOKEN"):
                # Token 过期时用账号密码重新登录一次
                self.token = ""
                self.login()
                return self._raw(method, path, body, auth, timeout, query, allow_retry=False)
            raise OwlError("HTTP %d：%s" % (e.code, detail or e.reason))
        except urllib.error.URLError as e:
            raise OwlError("无法连接 Owl-cad 服务（%s）：%s" % (self.base, e.reason))
        except TimeoutError:
            raise OwlError("请求 Owl-cad 超时（%ss）" % (timeout or self.timeout))
        if "application/json" in ct:
            try:
                return json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                return {}
        return raw

    def get(self, path: str, query: dict | None = None):
        return self._raw("GET", path, None, query=query)

    def post(self, path: str, body=None, timeout: float | None = None):
        return self._raw("POST", path, body if body is not None else {}, timeout=timeout)

    def download(self, path: str, query: dict | None = None) -> bytes:
        data = self._raw("GET", path, None, query=query)
        if not isinstance(data, (bytes, bytearray)):
            raise OwlError("下载失败：服务端未返回文件")
        return bytes(data)


CLIENT = OwlClient()


# ─────────────────────────── 数据精简 ───────────────────────────

def _project_summary(p: dict) -> dict:
    if not isinstance(p, dict):
        return {}
    bbox = p.get("bbox") or (p.get("meta") or {}).get("bbox")
    out = {
        "id": p.get("id"),
        "name": p.get("name"),
        "category": p.get("category"),
        "category_name": p.get("category_name"),
        "current_version": p.get("current_version"),
        "description": p.get("description") or "",
        "template_id": p.get("template_id") or "",
        "bbox_mm": bbox,
        "volume_mm3": p.get("volume") if p.get("volume") is not None else (p.get("meta") or {}).get("volume"),
        "updated_at": p.get("updated_at"),
    }
    if p.get("versions"):
        out["versions"] = [
            {"version": v.get("version"), "note": v.get("note"), "source": v.get("source"),
             "created_at": v.get("created_at"), "bbox_mm": (v.get("meta") or {}).get("bbox"),
             "volume_mm3": (v.get("meta") or {}).get("volume"),
             "has_step": bool((v.get("files") or {}).get("step")), "has_stl": bool((v.get("files") or {}).get("stl"))}
            for v in p["versions"]
        ]
    if p.get("template_params"):
        out["template_params"] = p.get("template_params")
    if p.get("params"):
        out["params"] = p.get("params")
    return out


def _pick(data: dict, keys: list[str]) -> dict:
    return {k: data.get(k) for k in keys if k in data}


# ─────────────────────────── 工具实现 ───────────────────────────

def tool_list_templates(args: dict) -> dict:
    r = CLIENT.get("/api/templates", {"category": args.get("category")})
    items = []
    for t in r.get("templates", []):
        items.append({
            "id": t.get("id"), "name": t.get("name"), "category": t.get("category"), "group": t.get("group"),
            "desc": t.get("desc"), "params": t.get("params") or [],
        })
    return {"count": len(items), "templates": items}


def tool_build_template(args: dict) -> dict:
    tid = str(args.get("template_id") or "").strip()
    if not tid:
        raise OwlError("缺少参数 template_id")
    r = CLIENT.post("/api/templates/%s/build" % urllib.parse.quote(tid, safe=""), {"params": args.get("params") or {}})
    return r


def tool_create_project_from_template(args: dict) -> dict:
    tid = str(args.get("template_id") or "").strip()
    if not tid:
        raise OwlError("缺少参数 template_id")
    body = {"template_id": tid, "params": args.get("params") or {}}
    if args.get("name"):
        body["name"] = str(args["name"])[:120]
    r = CLIENT.post("/api/projects/from-template", body, timeout=300)
    return {"ok": True, "project": _project_summary(r)}


def tool_list_projects(args: dict) -> dict:
    r = CLIENT.get("/api/projects")
    items = [_pick(p, ["id", "name", "category", "category_name", "current_version", "description",
                       "bbox", "volume", "template_id", "updated_at"]) for p in r.get("projects", [])]
    return {"count": len(items), "projects": items}


def tool_get_project(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    r = CLIENT.get("/api/projects/%s" % urllib.parse.quote(pid, safe=""))
    out = _project_summary(r)
    out["has_params"] = bool(r.get("template_id")) and not str(r.get("template_id", "")).startswith("import")
    msgs = r.get("messages") or []
    out["recent_messages"] = [
        {"role": m.get("role"), "kind": m.get("kind"), "content": (m.get("content") or "")[:600],
         "created_at": m.get("created_at")}
        for m in msgs[-6:]
    ]
    return out


def tool_get_project_params(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    return CLIENT.get("/api/projects/%s/params" % urllib.parse.quote(pid, safe=""))


def tool_update_project_params(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    params = args.get("params")
    if not pid:
        raise OwlError("缺少参数 project_id")
    if not isinstance(params, dict) or not params:
        raise OwlError("params 必须是非空对象，例如 {\"L\": 180}")
    body = {"params": params}
    if args.get("note"):
        body["note"] = str(args["note"])[:120]
    r = CLIENT.post("/api/projects/%s/params" % urllib.parse.quote(pid, safe=""), body, timeout=300)
    out = {"ok": r.get("ok"), "changed": r.get("changed"), "reply": r.get("reply"),
           "applied": r.get("applied"), "rejected": r.get("rejected"),
           "params": r.get("params"), "project": _project_summary(r.get("project") or {})}
    if r.get("version"):
        v = r["version"]
        out["version"] = {"version": v.get("version"), "note": v.get("note"),
                          "bbox_mm": (v.get("meta") or {}).get("bbox"), "volume_mm3": (v.get("meta") or {}).get("volume")}
    return out


def tool_run_project_code(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    code = str(args.get("code") or "")
    if not pid:
        raise OwlError("缺少参数 project_id")
    if not code.strip():
        raise OwlError("code 不能为空")
    body = {"code": code, "note": str(args.get("note") or "")[:300]}
    r = CLIENT.post("/api/projects/%s/run" % urllib.parse.quote(pid, safe=""), body, timeout=300)
    v = r.get("version") or {}
    return {"ok": r.get("ok"), "version": {"version": v.get("version"), "note": v.get("note"),
                                            "bbox_mm": (v.get("meta") or {}).get("bbox"),
                                            "volume_mm3": (v.get("meta") or {}).get("volume")},
            "project": _project_summary(r.get("project") or {})}


def tool_get_analysis(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    q = _pick(args, ["version", "material", "process", "infill", "batch"])
    r = CLIENT.get("/api/projects/%s/analysis" % urllib.parse.quote(pid, safe=""), q)
    est = r.get("estimate") or {}
    cost = est.get("cost") or {}
    return {
        "project_id": r.get("project_id"),
        "version": r.get("version"),
        "score": r.get("score"),
        "counts": r.get("counts"),
        "estimate": {
            "material": (est.get("material") or {}).get("name"),
            "process": (est.get("process") or {}).get("name"),
            "volume_cm3": est.get("volume_cm3"),
            "mass_g": est.get("mass_g"),
            "cost": {k: cost.get(k) for k in ("material", "process", "mold", "batch", "unit", "total", "total_batch")
                     if k in cost},
            "time_min": est.get("time_min"),
            "infill": est.get("infill"),
            "notes": est.get("notes"),
            "disclaimer": est.get("disclaimer"),
        },
        "dfm": r.get("dfm"),
    }


def tool_list_calculators(args: dict) -> dict:
    r = CLIENT.get("/api/calc")
    return {"calculators": r.get("calculators"), "disclaimer": r.get("disclaimer")}


def tool_run_calculator(args: dict) -> dict:
    key = str(args.get("key") or "").strip()
    if not key:
        raise OwlError("缺少参数 key；可先调用 list_calculators 查看可用计算器")
    inputs = args.get("inputs") or {}
    if not isinstance(inputs, dict):
        raise OwlError("inputs 必须是对象")
    return CLIENT.post("/api/calc/%s" % urllib.parse.quote(key, safe=""), {"inputs": inputs})


_EXPORT_KINDS = {
    "stl": ("model.stl", "stl"),
    "step": ("model.step", "step"),
    "dxf": ("flat.dxf", "dxf"),
    "flat_svg": ("flat.svg", "flat_svg"),
    "drawing_pdf": ("drawing.pdf", "drawing"),
    "drawing_svg": ("drawing.svg", "drawing"),
    "drawing_dxf": ("drawing.dxf", "drawing"),
    "3mf": ("model.3mf", "threemf"),
    "bom": ("bom.csv", "bom"),
    "quote_csv": ("quote.csv", "quote_csv"),
    "quote_pdf": ("quote.pdf", "quote_pdf"),
    "package": ("package.zip", "package"),
    "glb": ("model.glb", "glb"),
    "gltf": ("model.gltf", "gltf"),
    "usdz": ("model.usdz", "usdz"),
    "obj": ("model.obj", "obj"),
    "mtl": ("model.mtl", "mtl"),
    "3mf_colored": ("model.3mf", "3mf_colored"),
}


def tool_export_file(args: dict) -> dict:
    pid = str(args.get("project_id") or "").strip()
    kind = str(args.get("kind") or "").strip().lower()
    out_path = str(args.get("out_path") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    if kind not in _EXPORT_KINDS:
        raise OwlError("kind 必须是以下之一：%s" % ", ".join(_EXPORT_KINDS))
    if not out_path:
        raise OwlError("缺少参数 out_path（保存到本地的文件路径）")
    detail = CLIENT.get("/api/projects/%s" % urllib.parse.quote(pid, safe=""))
    version = int(args.get("version") or detail.get("current_version") or 1)
    name, _ = _EXPORT_KINDS[kind]
    q = _pick(args, ["material", "process", "infill", "batch", "color"])
    if kind == "3mf_colored":
        q["colored"] = "true"
    data = CLIENT.download("/api/projects/%s/versions/%d/%s" % (urllib.parse.quote(pid, safe=""), version, name), q)
    out_path = os.path.abspath(os.path.expanduser(out_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    return {"ok": True, "path": out_path, "bytes": len(data), "version": version, "kind": kind}


def tool_get_quote(args: dict) -> dict:
    """返回报价单 CSV 文本，便于模型直接读取/汇总。"""
    pid = str(args.get("project_id") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    detail = CLIENT.get("/api/projects/%s" % urllib.parse.quote(pid, safe=""))
    version = int(args.get("version") or detail.get("current_version") or 1)
    q = _pick(args, ["material", "process", "infill", "batch"])
    raw = CLIENT.download("/api/projects/%s/versions/%d/quote.csv" % (urllib.parse.quote(pid, safe=""), version), q)
    text = raw.decode("utf-8-sig", "replace")
    if len(text) > 12000:
        text = text[:12000] + "\n…（已截断，可用 export_file 保存完整文件）"
    return {"version": version, "csv": text}


def tool_import_model(args: dict) -> dict:
    path = str(args.get("path") or "").strip()
    filename = str(args.get("filename") or "").strip()
    data_b64 = str(args.get("data_b64") or "").strip()
    if path:
        if not os.path.isfile(path):
            raise OwlError("文件不存在：%s" % path)
        if not filename:
            filename = os.path.basename(path)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in (".step", ".stp", ".stl"):
            raise OwlError("仅支持 .step / .stp / .stl 文件")
        size = os.path.getsize(path)
        if size > 40 * 1024 * 1024:
            raise OwlError("模型文件超过 40 MB 上限")
        with open(path, "rb") as f:
            data_b64 = base64.b64encode(f.read()).decode("ascii")
    if not data_b64:
        raise OwlError("请提供 path（本地模型文件路径）或 data_b64")
    body = {
        "filename": filename or "model.step",
        "data_b64": data_b64,
        "name": str(args.get("name") or "")[:120],
        "category": str(args.get("category") or "general")[:40],
        "description": str(args.get("description") or "")[:4000],
    }
    r = CLIENT.post("/api/projects/import-model", body, timeout=300)
    return {"ok": True, "project": _project_summary(r.get("project") or {})}


# ─────────────────────────── 高级编辑工具（v1.3） ───────────────────────────

def _pid_of(args: dict) -> str:
    pid = str(args.get("project_id") or "").strip()
    if not pid:
        raise OwlError("缺少参数 project_id")
    return urllib.parse.quote(pid, safe="")


def _preview_brief(pv: dict | None) -> dict | None:
    if not isinstance(pv, dict):
        return None
    out = _pick(pv, ["token", "stl_url", "step_url", "meta", "line"])
    if isinstance(pv.get("code"), str):
        out["lines"] = len(pv["code"].splitlines())
    return out


def _feat_brief(f: dict) -> dict:
    nums = [{"id": n.get("id"), "label": n.get("label"), "value": n.get("value")} for n in (f.get("numeric") or [])]
    return {"line": f.get("line"), "end_line": f.get("end_line"), "call": f.get("call"), "target": f.get("target"),
            "suppressed": bool(f.get("suppressed")), "leaves_result": bool(f.get("stores") and "result" in (f.get("stores") or [])),
            "numeric": nums, "text": f.get("text")}


def _edit_brief(r: dict) -> dict:
    out = {"ok": r.get("ok"), "changed": r.get("changed"), "reply": r.get("reply")}
    if r.get("preview"):
        out["preview"] = _preview_brief(r.get("preview"))
    v = r.get("version")
    if isinstance(v, dict):
        out["version"] = {"version": v.get("version"), "note": v.get("note"),
                          "bbox_mm": (v.get("meta") or {}).get("bbox"), "volume_mm3": (v.get("meta") or {}).get("volume")}
        out["note"] = "已生成 v%s" % v.get("version")
    if "features" in r:
        out["features"] = [_feat_brief(f) for f in (r.get("features") or [])]
    if "variables" in r:
        out["variables"] = [_pick(x, ["name", "expr", "value", "line", "label"]) for x in (r.get("variables") or [])]
    if "value" in r:
        out["value"] = r.get("value")
    if "branch" in r:
        out["branch"] = _pick(r.get("branch") or {}, ["id", "name", "merged_into", "code"])
    if "conflicts" in r:
        out["conflicts"] = r.get("conflicts")
    return out


def tool_get_features(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/features" % _pid_of(args))
    return {"version": r.get("version"), "features": [_feat_brief(f) for f in (r.get("features") or [])],
            "variables": [_pick(x, ["name", "expr", "value", "line", "label"]) for x in (r.get("variables") or [])],
            "code": r.get("code")}


def tool_edit_feature(args: dict) -> dict:
    line = args.get("line")
    if not isinstance(line, int) or line < 1:
        raise OwlError("缺少参数 line（特征起始行号，来自 get_features）")
    body: dict = {"line": line, "preview": bool(args.get("preview"))}
    if isinstance(args.get("values"), dict) and args["values"]:
        body["values"] = args["values"]
    if args.get("suppress") is not None:
        body["suppress"] = bool(args["suppress"])
    if args.get("note"):
        body["note"] = str(args["note"])[:200]
    if "values" not in body and "suppress" not in body:
        raise OwlError("请提供 values（如 {\"n0\": 3}）或 suppress")
    return _edit_brief(CLIENT.post("/api/projects/%s/features/edit" % _pid_of(args), body, timeout=300))


def tool_insert_feature(args: dict) -> dict:
    kind = str(args.get("kind") or "").strip()
    if not kind:
        raise OwlError("缺少参数 kind（如 hole / fillet / chamfer / shell / rib / boss）")
    body = {"kind": kind, "params": args.get("params") or {}, "preview": bool(args.get("preview")),
            "note": str(args.get("note") or "")[:200]}
    if args.get("after_line") is not None:
        body["after_line"] = int(args["after_line"])
    return _edit_brief(CLIENT.post("/api/projects/%s/features/insert" % _pid_of(args), body, timeout=300))


def tool_reorder_feature(args: dict) -> dict:
    line = args.get("line")
    if not isinstance(line, int):
        raise OwlError("缺少参数 line")
    direction = str(args.get("direction") or "up").lower()
    if direction not in ("up", "down"):
        raise OwlError("direction 只能是 up 或 down")
    body = {"line": line, "direction": direction, "preview": bool(args.get("preview")),
            "note": str(args.get("note") or "")[:200]}
    return _edit_brief(CLIENT.post("/api/projects/%s/features/reorder" % _pid_of(args), body, timeout=300))


def tool_pick_operation(args: dict) -> dict:
    kind = str(args.get("kind") or "").strip().lower()
    if not kind:
        raise OwlError("缺少参数 kind（fillet / chamfer / hole / shell 等）")
    pick = args.get("pick")
    if not isinstance(pick, dict) or not pick.get("center"):
        raise OwlError("缺少参数 pick（如 {\"type\":\"edge\",\"center\":[x,y,z]}，中心点取拾取元素中点）")
    body = {"kind": kind, "pick": pick, "params": args.get("params") or {}, "preview": bool(args.get("preview")),
            "note": str(args.get("note") or "")[:200]}
    if args.get("after_line") is not None:
        body["after_line"] = int(args["after_line"])
    return _edit_brief(CLIENT.post("/api/projects/%s/pick-op" % _pid_of(args), body, timeout=300))


def tool_direct_op(args: dict) -> dict:
    op = str(args.get("op") or "").strip()
    if not op:
        raise OwlError("缺少参数 op（如 boolean_cylinder / boolean_box / offset / shell / mirror / linear_pattern 等）")
    body = {"op": op, "params": args.get("params") or {}, "preview": bool(args.get("preview")),
            "note": str(args.get("note") or "")[:200]}
    return _edit_brief(CLIENT.post("/api/projects/%s/direct-op" % _pid_of(args), body, timeout=300))


def tool_preview_code(args: dict) -> dict:
    code = str(args.get("code") or "")
    if not code.strip():
        raise OwlError("code 不能为空")
    r = CLIENT.post("/api/projects/%s/code/preview" % _pid_of(args), {"code": code}, timeout=300)
    return {"ok": r.get("ok"), "preview": _preview_brief(r.get("preview"))}


def tool_apply_code(args: dict) -> dict:
    code = str(args.get("code") or "")
    if not code.strip():
        raise OwlError("code 不能为空")
    body = {"code": code, "note": str(args.get("note") or "")[:300], "source": str(args.get("source") or "manual")}
    return _edit_brief(CLIENT.post("/api/projects/%s/code/apply" % _pid_of(args), body, timeout=300))


def tool_list_variables(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/variables" % _pid_of(args))
    return {"variables": [_pick(x, ["name", "expr", "value", "line", "label"]) for x in (r.get("variables") or [])]}


def tool_set_variable(args: dict) -> dict:
    name = str(args.get("name") or "").strip()
    expr = str(args.get("expr") if args.get("expr") is not None else "").strip()
    if not name or not expr:
        raise OwlError("缺少参数 name 或 expr")
    body = {"name": name, "expr": expr, "preview": bool(args.get("preview")), "note": str(args.get("note") or "")[:200]}
    return _edit_brief(CLIENT.post("/api/projects/%s/variables" % _pid_of(args), body, timeout=300))


def tool_list_configs(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/configs" % _pid_of(args))
    return {"schema": r.get("schema") or [],
            "configs": [_pick(c, ["id", "name", "values", "note", "meta"]) for c in (r.get("configs") or [])]}


def tool_compare_configs(args: dict) -> dict:
    r = CLIENT.post("/api/projects/%s/configs/compare" % _pid_of(args), {}, timeout=600)
    cols = [_pick(c, ["id", "name", "ok", "error", "bbox", "volume_cm3", "area_cm2", "mass_g", "cost_total", "estimate"])
            for c in (r.get("columns") or [])]
    return {"columns": cols, "param_rows": r.get("param_rows"), "metric_rows": r.get("metric_rows")}


def tool_apply_config(args: dict) -> dict:
    cid = args.get("config_id")
    if cid is None:
        raise OwlError("缺少参数 config_id（来自 list_configs）")
    q = "?preview=true" if args.get("preview") else ""
    r = CLIENT.post("/api/projects/%s/configs/%d/apply%s" % (_pid_of(args), int(cid), q), {}, timeout=300)
    out = _edit_brief(r)
    if r.get("config"):
        out["config"] = _pick(r["config"], ["id", "name", "values", "meta"])
    return out


def tool_mesh_analyze(args: dict) -> dict:
    q = _pick(args, ["version"])
    r = CLIENT.get("/api/projects/%s/mesh/analyze" % _pid_of(args), q)
    return _pick(r, ["ok", "version", "triangles", "vertices", "watertight", "boundary_edges", "nonmanifold_edges",
                     "inverted", "bbox", "issues", "wall", "support", "processed"])


def tool_mesh_process(args: dict) -> dict:
    ops = args.get("ops")
    if ops is None:
        ops = ["repair"]
    if not isinstance(ops, list) or not ops:
        raise OwlError("ops 必须是非空数组，元素取自 repair / simplify / orient / bed")
    body = {"ops": ops, "simplify_ratio": float(args.get("simplify_ratio", 0.5) or 0.5)}
    if args.get("version") is not None:
        body["version"] = int(args["version"])
    r = CLIENT.post("/api/projects/%s/mesh/process" % _pid_of(args), body, timeout=600)
    res = r.get("result") or {}
    return {"ok": r.get("ok"), "logs": r.get("logs"), "processed": r.get("processed"),
            "result": _pick(res, ["triangles", "watertight", "boundary_edges", "nonmanifold_edges", "bbox", "issues",
                                  "wall", "support"])}


def tool_list_branches(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/branches" % _pid_of(args))
    return {"branches": [_pick(b, ["id", "name", "is_default", "merged_into", "base_version", "note", "lines", "updated_at"])
                         for b in (r.get("branches") or [])]}


# ─────────────────────────── 工艺深化工具（v1.4 / v1.5） ───────────────────────────

def tool_dfm_mold(args: dict) -> dict:
    body = _pick(args, ["draft_min", "max_wall", "min_wall", "version"])
    return CLIENT.post("/api/projects/%s/dfm/mold" % _pid_of(args), body, timeout=300)


def tool_print_orientation(args: dict) -> dict:
    body = _pick(args, ["version", "limit"])
    return CLIENT.post("/api/projects/%s/print3d/analyze" % _pid_of(args), body, timeout=300)


def tool_print_slice(args: dict) -> dict:
    body = _pick(args, ["slicer", "version"])
    return CLIENT.post("/api/projects/%s/print3d/slice" % _pid_of(args), body, timeout=600)


def tool_nest_layout(args: dict) -> dict:
    if not (args.get("dxf_text") or args.get("dxf_b64")):
        raise OwlError("需要 dxf_text 或 dxf_b64 作为套料图形来源")
    keys = ["dxf_text", "dxf_b64", "sheet_w", "sheet_h", "gap", "margin", "allow_rotate", "qty", "qtys", "max_sheets", "version"]
    r = CLIENT.post("/api/projects/%s/nest" % _pid_of(args), _pick(args, keys), timeout=300)
    return _pick(r, ["ok", "token", "version", "result", "svg_url", "dxf_url", "error"])


def tool_cam_toolpath(args: dict) -> dict:
    keys = ["source", "dxf_text", "dxf_b64", "version", "tool_d", "depth", "stepdown", "feed", "plunge", "safe_z",
            "spindle", "post"]
    r = CLIENT.post("/api/projects/%s/cam" % _pid_of(args), _pick(args, keys), timeout=300)
    out = _pick(r, ["ok", "params", "info", "nc_url", "svg_url", "error"])
    if isinstance(r.get("gcode"), str):
        out["gcode_head"] = r["gcode"][:1500]
    if isinstance(r.get("svg"), str):
        out["svg_bytes"] = len(r["svg"])
    return out


def tool_list_stdparts(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/stdparts" % _pid_of(args))
    groups = r.get("groups") or []
    return {"count": len(groups),
            "groups": [_pick(g, ["key", "name", "desc", "sizes", "fields"]) for g in groups]}


def tool_build_stdpart(args: dict) -> dict:
    group = str(args.get("group") or "").strip()
    if not group:
        raise OwlError("缺少参数 group；可先调用 list_stdparts 查看分组")
    body: dict = {"group": group, "apply": bool(args.get("apply"))}
    for k in ("size", "length", "params", "module", "teeth", "width", "bore"):
        if args.get(k) is not None:
            body[k] = args[k]
    r = CLIENT.post("/api/projects/%s/stdparts" % _pid_of(args), body, timeout=300)
    return _pick(r, ["ok", "stdpart", "spec", "preview", "version", "code"])


def tool_tolerance_stack(args: dict) -> dict:
    stack = args.get("stack")
    if not stack:
        raise OwlError("缺少参数 stack（尺寸链字典 {\"dims\": [...]} 或尺寸列表）")
    body: dict = {"stack": stack}
    for k in ("samples", "seed"):
        if args.get(k) is not None:
            body[k] = args[k]
    return CLIENT.post("/api/projects/%s/tolerance" % _pid_of(args), body, timeout=120)


def tool_fea_materials(args: dict) -> dict:
    return CLIENT.get("/api/projects/%s/fea/materials" % _pid_of(args))


def tool_fea_static(args: dict) -> dict:
    keys = ["material", "fixed", "load_face", "force", "max_elems", "gravity", "version"]
    r = CLIENT.post("/api/projects/%s/fea" % _pid_of(args), _pick(args, keys), timeout=600)
    out = _pick(r, ["ok", "material", "mesh", "fixed", "load_face", "force", "gravity", "max_disp", "max_disp_node",
                    "max_vm_mpa", "max_vm_center", "safety_factor", "verdict", "warnings", "vm_hist", "reaction"])
    if r.get("voxels") is not None:
        out["voxel_count"] = len(r.get("voxels") or [])
    return out


def tool_topology_optimize(args: dict) -> dict:
    keys = ["vol_frac", "material", "fixed", "load_face", "force", "max_elems", "iterations", "penalty", "filter_r",
            "move", "cutoff", "gravity", "version"]
    r = CLIENT.post("/api/projects/%s/topopt" % _pid_of(args), _pick(args, keys), timeout=900)
    return _pick(r, ["ok", "result", "preview"])


def tool_lattice_fill(args: dict) -> dict:
    keys = ["kind", "cell", "thickness", "max_dim", "version"]
    r = CLIENT.post("/api/projects/%s/lattice" % _pid_of(args), _pick(args, keys), timeout=600)
    return _pick(r, ["ok", "result", "preview"])


def tool_ecad_parse(args: dict) -> dict:
    if args.get("demo"):
        r = CLIENT.post("/api/projects/%s/ecad/demo" % _pid_of(args), {}, timeout=120)
        return _pick(r, ["ok", "pcb", "demo"])
    text = str(args.get("text") or "")
    if not text.strip():
        raise OwlError("缺少参数 text（KiCad .kicad_pcb 文本），或传 demo=true 加载演示板")
    body: dict = {"text": text}
    if args.get("heights") is not None:
        body["heights"] = args["heights"]
    r = CLIENT.post("/api/projects/%s/ecad/parse" % _pid_of(args), body, timeout=120)
    return _pick(r, ["ok", "pcb", "demo"])


def tool_ecad_analyze(args: dict) -> dict:
    keys = ["enclosure", "clearance", "standoff", "wall", "heights"]
    return CLIENT.post("/api/projects/%s/ecad/analyze" % _pid_of(args), _pick(args, keys), timeout=120)


def tool_import_2d(args: dict) -> dict:
    kind = str(args.get("kind") or "svg").strip().lower()
    if kind not in ("svg", "dxf"):
        raise OwlError("kind 必须是 svg 或 dxf")
    body: dict = {"kind": kind, "thickness": float(args.get("thickness", 5) or 5), "apply": bool(args.get("apply"))}
    if args.get("name"):
        body["name"] = str(args["name"])[:120]
    if kind == "svg":
        if not args.get("text"):
            raise OwlError("SVG 导入需要参数 text（SVG 文本）")
        body["text"] = str(args["text"])
    else:
        if args.get("dxf_b64"):
            body["dxf_b64"] = str(args["dxf_b64"])
        elif args.get("text"):
            body["dxf_b64"] = base64.b64encode(str(args["text"]).encode("utf-8")).decode("ascii")
        else:
            raise OwlError("DXF 导入需要参数 dxf_b64 或 text")
    r = CLIENT.post("/api/projects/%s/import/2d" % _pid_of(args), body, timeout=300)
    return _pick(r, ["ok", "loops", "info", "preview", "version"])


def tool_image_to_model(args: dict) -> dict:
    path = str(args.get("path") or "").strip()
    b64 = str(args.get("image") or "").strip()
    if path:
        if not os.path.isfile(path):
            raise OwlError("文件不存在：%s" % path)
        if os.path.getsize(path) > 8 * 1024 * 1024:
            raise OwlError("图片超过 8 MB 上限")
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
    if not b64:
        raise OwlError("请提供 path（本地图片路径）或 image（base64 / data URL）")
    body: dict = {"image": b64}
    for k in ("mode", "width_mm", "max_height", "base", "max_px", "threshold", "invert", "name"):
        if args.get(k) is not None:
            body[k] = args[k]
    r = CLIENT.post("/api/projects/%s/image-to-model" % _pid_of(args), body, timeout=300)
    return _pick(r, ["ok", "info", "preview"])


def tool_drawing_adv(args: dict) -> dict:
    body: dict = {}
    if args.get("spec") is not None:
        body["spec"] = args["spec"]
    if args.get("version") is not None:
        body["version"] = int(args["version"])
    r = CLIENT.post("/api/projects/%s/drawing-adv" % _pid_of(args), body, timeout=300)
    return _pick(r, ["ok", "token", "version", "pages", "title", "holes", "gdt", "bom", "view_order", "section",
                     "detail", "edge_count", "spec", "svg_url", "dxf_url"])


def tool_motion_simulate(args: dict) -> dict:
    body = _pick(args, ["drivers", "kind", "frames", "check_every", "size", "duration", "yaw", "pitch"])
    r = CLIENT.post("/api/projects/%s/assembly/motion" % _pid_of(args), body, timeout=600)
    return _pick(r, ["ok", "frames", "duration_ms", "gif_url", "gif_kb", "has_collision", "collisions", "timeline",
                     "drivers", "token", "error"])


def tool_collab_members(args: dict) -> dict:
    r = CLIENT.get("/api/projects/%s/collab/members" % _pid_of(args))
    ms = r.get("members") or []
    return {"count": len(ms), "members": ms}


def tool_sheet_forming_check(args: dict) -> dict:
    payload = args.get("payload")
    if not isinstance(payload, dict):
        payload = _pick(args, ["thickness", "material", "louvers", "bridges", "pem", "countersinks", "reliefs", "hems"])
    if not payload.get("thickness"):
        payload["thickness"] = 1.5
    return CLIENT.post("/api/projects/%s/sheet/forming-calc" % _pid_of(args), payload, timeout=120)


def tool_sheet_unfold(args: dict) -> dict:
    body: dict = {}
    if args.get("table") is not None:
        body["table"] = args["table"]
    r = CLIENT.post("/api/projects/%s/sheet/unfold" % _pid_of(args), body, timeout=120)
    out = _pick(r, ["ok", "table", "unfold"])
    if isinstance(r.get("svg"), str):
        out["svg_bytes"] = len(r["svg"])
    return out


def tool_design_agent(args: dict) -> dict:
    goal = str(args.get("goal") or "").strip()
    if not goal:
        raise OwlError("缺少参数 goal（设计目标，≤1000 字）")
    body = {"goal": goal[:1000], "max_rounds": int(args.get("max_rounds", 3) or 3), "apply": bool(args.get("apply"))}
    r = CLIENT.post("/api/projects/%s/agent" % _pid_of(args), body, timeout=900)
    out = _pick(r, ["ok", "error", "stopped", "duration_s", "diff", "code", "preview", "agent", "version"])
    if r.get("rounds"):
        out["rounds"] = [{"iter": x.get("iter"), "action": x.get("action"), "ok": x.get("ok"), "reply": x.get("reply"),
                          "error": x.get("error")} for x in r["rounds"]]
    return out


# ─────────────────────────── 工具定义 ───────────────────────────

def _schema(props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props or {}, "required": required or [], "additionalProperties": False}


S_PROJECT_ID = {"type": "string", "description": "项目 ID（来自 create_project_from_template / list_projects）"}
S_TEMPLATE_ID = {"type": "string", "description": "模板 ID（来自 list_templates，例如 box、flange 等）"}
S_PARAMS = {"type": "object", "description": "参数字典，键为模板参数名，值为数值/字符串/布尔", "additionalProperties": True}

TOOLS = [
    {
        "name": "list_templates",
        "description": "列出 Owl-cad 内置参数化模板（塑胶外壳、钣金、机械标准件等）及其可调参数。",
        "inputSchema": _schema({"category": {"type": "string", "description": "可选，按分类过滤，如 plastic_enclosure / mechanical / sheet_metal"}}),
        "fn": tool_list_templates,
    },
    {
        "name": "build_template",
        "description": "按参数构建模板并返回生成的 build123d 参数化脚本（不创建项目）。用于预览脚本或调试参数。",
        "inputSchema": _schema({"template_id": S_TEMPLATE_ID, "params": S_PARAMS}, ["template_id"]),
        "fn": tool_build_template,
    },
    {
        "name": "create_project_from_template",
        "description": "用模板 + 参数创建新项目并生成 3D 模型（STEP/STL 等），返回项目 ID 与当前版本包围盒/体积。",
        "inputSchema": _schema({"template_id": S_TEMPLATE_ID, "params": S_PARAMS, "name": {"type": "string", "description": "项目名称（可选）"}}, ["template_id"]),
        "fn": tool_create_project_from_template,
    },
    {
        "name": "list_projects",
        "description": "列出当前用户的全部项目（ID、名称、分类、当前版本、包围盒、体积）。",
        "inputSchema": _schema(),
        "fn": tool_list_projects,
    },
    {
        "name": "get_project",
        "description": "获取项目详情：当前版本、版本历史、模板参数、最近对话消息。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_get_project,
    },
    {
        "name": "get_project_params",
        "description": "读取项目可调参数列表（名称、当前值、范围、单位）。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_get_project_params,
    },
    {
        "name": "update_project_params",
        "description": "修改项目参数并重建 3D 模型，生成新版本。参数超出范围会被拒绝并在 rejected 中说明。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "params": S_PARAMS, "note": {"type": "string", "description": "版本备注（可选）"}}, ["project_id", "params"]),
        "fn": tool_update_project_params,
    },
    {
        "name": "run_project_code",
        "description": "直接运行一段 build123d 脚本（必须以 result = ... 输出实体），为项目生成新版本。沙箱禁止网络、子进程与工作目录外写入。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "code": {"type": "string", "description": "build123d Python 脚本"}, "note": {"type": "string"}}, ["project_id", "code"]),
        "fn": tool_run_project_code,
    },
    {
        "name": "get_analysis",
        "description": "对项目指定版本做可制造性分析：DFM 评分/问题列表、材料与工艺成本估算、质量、加工时间。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "version": {"type": "integer", "description": "版本号（默认当前版本）"},
            "material": {"type": "string", "description": "材料 key（可选，如 abs、al6061、ss304）"},
            "process": {"type": "string", "description": "工艺 key（可选，如 fdm、sla、injection、cnc、sheet_metal）"},
            "infill": {"type": "number", "description": "填充率 %（FDM/SLA 有效，默认 25）"},
            "batch": {"type": "integer", "description": "批量（注塑有效，默认 1000）"},
        }, ["project_id"]),
        "fn": tool_get_analysis,
    },
    {
        "name": "get_quote",
        "description": "生成并返回项目报价单 CSV 文本（按指定材料/工艺/填充/批量）。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "version": {"type": "integer"},
            "material": {"type": "string"},
            "process": {"type": "string"},
            "infill": {"type": "number"},
            "batch": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_get_quote,
    },
    {
        "name": "export_file",
        "description": "下载项目导出文件到本地路径：stl / step / dxf / flat_svg / drawing_pdf / drawing_svg / drawing_dxf / 3mf / 3mf_colored（带颜色装配 3MF）/ glb / gltf / usdz（AR 快速查看）/ obj / mtl / bom / quote_csv / quote_pdf / package（全部打包 ZIP）。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "enum": list(_EXPORT_KINDS.keys())},
            "out_path": {"type": "string", "description": "本地保存路径（绝对路径或相对当前目录）"},
            "version": {"type": "integer"},
            "material": {"type": "string"},
            "process": {"type": "string"},
            "infill": {"type": "number"},
            "batch": {"type": "integer"},
            "color": {"type": "string", "description": "GLB/OBJ 等单色导出时的十六进制颜色，如 #b8c0cc"},
        }, ["project_id", "kind", "out_path"]),
        "fn": tool_export_file,
    },
    {
        "name": "list_calculators",
        "description": "列出机械设计选型校核计算器（轴承寿命、螺栓扭矩、轴扭转、齿轮、弹簧、梁挠度）及输入参数。",
        "inputSchema": _schema(),
        "fn": tool_list_calculators,
    },
    {
        "name": "run_calculator",
        "description": "运行校核计算器。先调用 list_calculators 获取 key 与输入项；返回结果摘要、判定（ok/warn/bad）、计算步骤与说明。",
        "inputSchema": _schema({"key": {"type": "string", "description": "计算器 key，如 bearing_life / bolt_torque / shaft_torsion / gear_check / spring_check / beam_deflection"}, "inputs": {"type": "object", "description": "输入参数，省略则用默认值", "additionalProperties": True}}, ["key"]),
        "fn": tool_run_calculator,
    },
    {
        "name": "import_model",
        "description": "导入本地 STEP/STP/STL 文件为新项目（≤40MB）。STEP 可测量/导出/报价，STL 仅预览/导出。",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "本地文件路径（MCP 服务端所在机器）"},
            "filename": {"type": "string", "description": "覆盖文件名（可选）"},
            "name": {"type": "string", "description": "项目名称（可选）"},
            "category": {"type": "string", "description": "分类 key（可选，默认 general）"},
            "description": {"type": "string"},
        }),
        "fn": tool_import_model,
    },
    {
        "name": "get_features",
        "description": "读取项目脚本的特征树（每个特征的起止行号、调用、可编辑数值 n0/n1… 及其标签、是否被抑制）与变量表。编辑特征前先调用它取得 line 与 numeric id。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_get_features,
    },
    {
        "name": "edit_feature",
        "description": "编辑特征树中的某个特征：按 values（如 {\"n0\": 3}，key 为 numeric id 或标签）修改数值，或 suppress=true/false 抑制/恢复。preview=true 只生成预览不建版本；否则生成新版本。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "line": {"type": "integer", "description": "特征起始行号（来自 get_features）"},
            "values": {"type": "object", "description": "数值修改，如 {\"n0\": 3}", "additionalProperties": True},
            "suppress": {"type": "boolean", "description": "true=抑制该特征，false=恢复"},
            "preview": {"type": "boolean", "description": "只预览不落库（默认 false）"},
            "note": {"type": "string"},
        }, ["project_id", "line"]),
        "fn": tool_edit_feature,
    },
    {
        "name": "insert_feature",
        "description": "插入新特征（hole 孔 / fillet 倒圆 / chamfer 倒角 / shell 抽壳 / boss 凸台 / rib 加强筋等）。after_line 省略则追加到末尾；preview=true 只预览。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "description": "特征类型，如 hole / fillet / chamfer / shell / boss / rib"},
            "params": {"type": "object", "description": "特征参数，如 {\"d\": 6, \"depth\": 12, \"x\": 0, \"y\": 0, \"z\": -1}", "additionalProperties": True},
            "after_line": {"type": "integer", "description": "插到该行特征之后（可选）"},
            "preview": {"type": "boolean"},
            "note": {"type": "string"},
        }, ["project_id", "kind"]),
        "fn": tool_insert_feature,
    },
    {
        "name": "reorder_feature",
        "description": "上移/下移特征（up / down）。若交换会破坏依赖（例如把倒圆移到实体创建之前）会被拒绝。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "line": {"type": "integer"},
            "direction": {"type": "string", "enum": ["up", "down"]},
            "preview": {"type": "boolean"},
            "note": {"type": "string"},
        }, ["project_id", "line", "direction"]),
        "fn": tool_reorder_feature,
    },
    {
        "name": "pick_operation",
        "description": "拾取驱动编辑：根据拾取到的边/面中心点，在模型上追加（或插入到 after_line 之后）倒圆/倒角/打孔等操作。边倒圆时 pick.center 取边中点；打孔时 pick.center 取面中心。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "description": "fillet / chamfer / hole 等"},
            "pick": {"type": "object", "description": "拾取元素，如 {\"type\": \"edge\", \"center\": [x, y, z]}", "additionalProperties": True},
            "params": {"type": "object", "description": "操作参数，如倒圆 {\"radius\": 2, \"tol\": 1.5} 或孔 {\"d\": 6, \"depth\": 10, \"axis\": \"z\"}", "additionalProperties": True},
            "after_line": {"type": "integer"},
            "preview": {"type": "boolean"},
            "note": {"type": "string"},
        }, ["project_id", "kind", "pick"]),
        "fn": tool_pick_operation,
    },
    {
        "name": "direct_op",
        "description": "直接编辑与布尔：整体偏移/抽壳/增厚、倒圆倒角、基本体（圆柱/盒）加减、分割/炸开/合并/镜像/阵列。op 名称如 boolean_cylinder / boolean_box / offset / shell / mirror / linear_pattern。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "op": {"type": "string"},
            "params": {"type": "object", "additionalProperties": True},
            "preview": {"type": "boolean"},
            "note": {"type": "string"},
        }, ["project_id", "op"]),
        "fn": tool_direct_op,
    },
    {
        "name": "preview_code",
        "description": "预览一段 build123d 脚本的运行结果（包围盒/体积/孔数），不创建版本。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "code": {"type": "string"}}, ["project_id", "code"]),
        "fn": tool_preview_code,
    },
    {
        "name": "apply_code",
        "description": "把 build123d 脚本确认落库为新版本（先 preview_code 检查再 apply_code 更稳妥）。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "code": {"type": "string"}, "note": {"type": "string"},
                                "source": {"type": "string", "description": "feature / sketch / direct / manual / ai / config"}},
                               ["project_id", "code"]),
        "fn": tool_apply_code,
    },
    {
        "name": "list_variables",
        "description": "读取项目脚本顶层的参数变量表（名称、表达式、当前值、注释标签）。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_list_variables,
    },
    {
        "name": "set_variable",
        "description": "修改变量表达式的值（支持四则运算表达式，如 8*2+1）并重建模型；preview=true 只预览。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "name": {"type": "string"}, "expr": {"type": "string"},
                                "preview": {"type": "boolean"}, "note": {"type": "string"}},
                               ["project_id", "name", "expr"]),
        "fn": tool_set_variable,
    },
    {
        "name": "list_configs",
        "description": "列出项目的参数配置表（多变体方案：名称、参数取值、上次构建的指标）及可配置参数 schema。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_list_configs,
    },
    {
        "name": "compare_configs",
        "description": "批量运行所有配置方案，返回并排对比表（包围盒/体积/面积/质量/成本），用于方案选型。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_compare_configs,
    },
    {
        "name": "apply_config",
        "description": "把某个配置方案的参数应用到项目并重建（preview=true 只预览），生成新版本。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "config_id": {"type": "integer"}, "preview": {"type": "boolean"}},
                               ["project_id", "config_id"]),
        "fn": tool_apply_config,
    },
    {
        "name": "mesh_analyze",
        "description": "对项目 STL 网格做打印前分析：是否水密、开放边/非流形边、退化面、壁厚估算与悬垂支撑提示。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "version": {"type": "integer"}}, ["project_id"]),
        "fn": tool_mesh_analyze,
    },
    {
        "name": "mesh_process",
        "description": "打印前网格处理：repair 修复 / simplify 简化（保持水密）/ orient 自动摆向 / bed 落到工作台 Z=0，返回处理后的分析结果与可下载 STL 地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "ops": {"type": "array", "items": {"type": "string", "enum": ["repair", "simplify", "orient", "bed"]}},
            "simplify_ratio": {"type": "number", "description": "简化比例 0.02~0.95，默认 0.5"},
            "version": {"type": "integer"},
        }, ["project_id", "ops"]),
        "fn": tool_mesh_process,
    },
    {
        "name": "list_branches",
        "description": "列出项目的设计分支（名称、是否主分支、是否已合并、行数、更新时间）。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_list_branches,
    },
    {
        "name": "dfm_mold_analysis",
        "description": "注塑/压铸 DFM 分析：基于 STL 网格与零件元数据检查拔模角、壁厚（过薄/过厚）、倒扣/侧凹、尖角与深腔，给出风险列表与修改建议。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "draft_min": {"type": "number", "description": "最小拔模角（度），默认 1.0"},
            "min_wall": {"type": "number", "description": "最小允许壁厚 mm，默认按材料估算"},
            "max_wall": {"type": "number", "description": "最大允许壁厚 mm"},
            "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_dfm_mold,
    },
    {
        "name": "print_orientation",
        "description": "3D 打印摆向分析：给出多种候选摆向的支撑体积、悬垂面积、底面积、高度与耗时估算，推荐最佳摆向，并列出本机检测到的切片软件。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "version": {"type": "integer"}, "limit": {"type": "integer", "description": "候选摆向数量 4~24"}}, ["project_id"]),
        "fn": tool_print_orientation,
    },
    {
        "name": "print_slice",
        "description": "调用本机切片软件（Cura / PrusaSlicer / OrcaSlicer / Bambu Studio / Creality Print）切片并生成 G-code；未检测到切片软件时返回说明。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID, "slicer": {"type": "string", "description": "指定切片器路径，省略用自动检测"}, "version": {"type": "integer"}}, ["project_id"]),
        "fn": tool_print_slice,
    },
    {
        "name": "nest_layout",
        "description": "2D 套料排版：把 DXF 中的闭合轮廓（来自 dxf_text / dxf_b64，或版本展开图 flat.dxf）在板材上自动排样，返回每张板的放置结果、利用率及 SVG/DXF 下载地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "dxf_text": {"type": "string"}, "dxf_b64": {"type": "string", "description": "DXF 文件 base64"},
            "sheet_w": {"type": "number", "description": "板材宽 mm，默认 300"}, "sheet_h": {"type": "number", "description": "板材高 mm，默认 200"},
            "gap": {"type": "number"}, "margin": {"type": "number"},
            "allow_rotate": {"type": "boolean"}, "qty": {"type": "integer", "description": "每个零件数量，默认 1"},
            "qtys": {"type": "array", "items": {"type": "integer"}, "description": "按轮廓分别指定数量"},
            "max_sheets": {"type": "integer"}, "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_nest_layout,
    },
    {
        "name": "cam_toolpath",
        "description": "CAM 刀路生成：对套料结果（source=nest）、版本展开图（source=version）或给定 DXF（source=dxf）生成 2.5D 型腔铣削 G-code（grbl / linuxcnc / marlin 后处理），返回切削参数、统计与 .nc 下载地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "source": {"type": "string", "enum": ["nest", "version", "dxf"]},
            "dxf_text": {"type": "string"}, "dxf_b64": {"type": "string"}, "version": {"type": "integer"},
            "tool_d": {"type": "number", "description": "刀具直径 mm，默认 3.175"},
            "depth": {"type": "number", "description": "总切深 mm"}, "stepdown": {"type": "number", "description": "每层下刀 mm"},
            "feed": {"type": "number", "description": "切削进给 mm/min"}, "plunge": {"type": "number"}, "safe_z": {"type": "number"},
            "spindle": {"type": "integer", "description": "主轴转速 RPM"}, "post": {"type": "string", "enum": ["grbl", "linuxcnc", "marlin"]},
        }, ["project_id"]),
        "fn": tool_cam_toolpath,
    },
    {
        "name": "list_stdparts",
        "description": "列出标准件库分组（螺栓/螺母/垫圈/轴承/销/键/挡圈/齿轮/型材等）及每组可选规格与参数。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_list_stdparts,
    },
    {
        "name": "build_stdpart",
        "description": "按分组与规格生成标准件参数化脚本（螺栓/螺母/轴承/齿轮/型材等），可先预览，apply=true 时提交为新版本。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "group": {"type": "string", "description": "分组 key（来自 list_stdparts）"},
            "size": {"type": "string", "description": "规格，如 M6、6204、M3x12"},
            "length": {"type": "number"}, "params": {"type": "object", "additionalProperties": True},
            "module": {"type": "number"}, "teeth": {"type": "integer"}, "width": {"type": "number"}, "bore": {"type": "number"},
            "apply": {"type": "boolean", "description": "true 时直接生成新版本"},
        }, ["project_id", "group"]),
        "fn": tool_build_stdpart,
    },
    {
        "name": "tolerance_stack",
        "description": "尺寸链公差分析：输入尺寸链（各环名义值/公差/分布/增减环与目标），返回极值法（WC）、均方根法（RSS）、蒙特卡洛（MC）统计、超差率与贡献排序。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "stack": {"type": "object", "description": "尺寸链：{dims:[{name,nominal,plus,minus,dist,sens}], target:{nominal,plus,minus}} 或尺寸数组", "additionalProperties": True},
            "samples": {"type": "integer", "description": "蒙特卡洛样本数 1000~200000，默认 20000"},
            "seed": {"type": "integer"},
        }, ["project_id", "stack"]),
        "fn": tool_tolerance_stack,
    },
    {
        "name": "fea_materials",
        "description": "列出有限元分析可用材料（PLA/PETG/ABS/尼龙/铝/钢等，含弹性模量、泊松比、屈服强度、密度）及约束/加载面选项。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_fea_materials,
    },
    {
        "name": "fea_static",
        "description": "静力学有限元分析（体素八节点单元）：给定材料、固定面、加载面与力向量，返回最大位移、最大等效应力、安全系数、判定与应力分布直方图。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "material": {"type": "string", "description": "材料 key，来自 fea_materials"},
            "fixed": {"type": "string", "description": "固定面 auto / x- / x+ / y- / y+ / z- / z+，默认 auto"},
            "load_face": {"type": "string", "description": "加载面，默认 auto"},
            "force": {"type": "array", "items": {"type": "number"}, "description": "总力向量 [Fx,Fy,Fz] N，默认 [0,0,-10]"},
            "max_elems": {"type": "integer", "description": "最大单元数 100~3000，默认 1200"},
            "gravity": {"type": "number", "description": "重力加速度倍率（自重），默认 0"},
            "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_fea_static,
    },
    {
        "name": "topology_optimize",
        "description": "SIMP 拓扑优化（最小柔度）：在给定体积分数下迭代优化材料分布，返回优化结果统计与优化后 STL 预览地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "vol_frac": {"type": "number", "description": "保留体积分数 0.1~0.9，默认 0.4"},
            "material": {"type": "string"}, "fixed": {"type": "string"}, "load_face": {"type": "string"},
            "force": {"type": "array", "items": {"type": "number"}},
            "max_elems": {"type": "integer", "description": "最大单元数 100~2000"},
            "iterations": {"type": "integer", "description": "迭代次数 3~60，默认 18"},
            "penalty": {"type": "number"}, "filter_r": {"type": "number"}, "move": {"type": "number"},
            "cutoff": {"type": "number", "description": "实体提取阈值 0.1~0.95，默认 0.5"},
            "gravity": {"type": "number"}, "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_topology_optimize,
    },
    {
        "name": "lattice_fill",
        "description": "晶格填充：把零件内部替换为给定类型（gyroid / diamond / primitive 等）与晶胞尺寸的晶格结构，返回统计与 STL 预览地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "description": "晶格类型，如 gyroid / diamond / primitive"},
            "cell": {"type": "number", "description": "晶胞尺寸 mm，默认 12"},
            "thickness": {"type": "number", "description": "晶格壁厚 mm，默认 1.5"},
            "max_dim": {"type": "integer", "description": "体素分辨率上限 12~90，默认 44"},
            "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_lattice_fill,
    },
    {
        "name": "ecad_parse",
        "description": "导入 KiCad .kicad_pcb 文本并解析出板框、安装孔、连接器与元件高度；demo=true 加载内置演示板。解析结果会保存到项目供 ecad_analyze 使用。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "text": {"type": "string", "description": "KiCad .kicad_pcb 文本内容"},
            "heights": {"type": "object", "additionalProperties": True, "description": "按封装/位号覆盖元件高度 mm"},
            "demo": {"type": "boolean", "description": "true 时加载演示板，忽略 text"},
        }, ["project_id"]),
        "fn": tool_ecad_parse,
    },
    {
        "name": "ecad_analyze",
        "description": "PCB 与外壳配合分析：检查板框/安装孔与外壳、元件高度与顶面间隙、螺丝柱与连接器开孔位置冲突，给出间隙与调整建议。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "enclosure": {"type": "object", "description": "外壳矩形 {x,y,w,h,d} 或板框偏移列表", "additionalProperties": True},
            "clearance": {"type": "number", "description": "板边到内壁最小间隙 mm，默认 0.5"},
            "standoff": {"type": "number", "description": "底面到板底高度 mm"},
            "wall": {"type": "number", "description": "外壳壁厚 mm，默认 2"},
            "heights": {"type": "object", "additionalProperties": True},
        }, ["project_id"]),
        "fn": tool_ecad_analyze,
    },
    {
        "name": "import_2d_sketch",
        "description": "导入 2D 轮廓（SVG 文本或 DXF）并拉伸为 3D 零件：自动识别闭合轮廓（含孔），生成参数化脚本，可预览，apply=true 提交为新版本。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "enum": ["svg", "dxf"]},
            "text": {"type": "string", "description": "SVG 文本，或 DXF 文本（kind=dxf 时与 dxf_b64 二选一）"},
            "dxf_b64": {"type": "string", "description": "DXF 文件 base64"},
            "thickness": {"type": "number", "description": "拉伸厚度 mm，默认 5"},
            "name": {"type": "string"}, "apply": {"type": "boolean"},
        }, ["project_id", "kind"]),
        "fn": tool_import_2d,
    },
    {
        "name": "image_to_model",
        "description": "图片转 3D 浮雕/铭牌：把 PNG/JPG 转为可打印网格（relief 高度浮雕 / plate 平面凸起），返回网格信息与 STL/STEP 预览地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "path": {"type": "string", "description": "本地图片路径（≤8MB）"},
            "image": {"type": "string", "description": "图片 base64 或 data URL（与 path 二选一）"},
            "mode": {"type": "string", "enum": ["relief", "plate"]},
            "width_mm": {"type": "number", "description": "模型宽度 mm，默认 60"},
            "max_height": {"type": "number", "description": "浮雕/凸起高度 mm，默认 3"},
            "base": {"type": "number", "description": "底板厚度 mm，默认 1"},
            "max_px": {"type": "integer", "description": "采样分辨率 16~160，默认 72"},
            "threshold": {"type": "number", "description": "二值化阈值（plate 用）"}, "invert": {"type": "boolean"},
        }, ["project_id"]),
        "fn": tool_image_to_model,
    },
    {
        "name": "drawing_adv",
        "description": "生成高级工程图（GB 风格多页图纸）：自动三视图+剖视图+局部放大、孔表、形位公差、BOM、标题栏，返回图元统计与 SVG/DXF 下载地址。可传 spec 覆盖标题、比例、图幅与视图设置。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "spec": {"type": "object", "additionalProperties": True, "description": "图纸规格覆盖项；省略沿用已保存或自动推断"},
            "version": {"type": "integer"},
        }, ["project_id"]),
        "fn": tool_drawing_adv,
    },
    {
        "name": "motion_simulate",
        "description": "装配运动仿真：按驱动定义（drivers，省略用默认）生成多帧旋转/爆炸动画 GIF，可选逐帧干涉检查，返回帧数、干涉列表、时间线与 GIF 下载地址。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "drivers": {"type": "array", "items": {"type": "object", "additionalProperties": True}, "description": "驱动列表 [{item,kind,axis,angle/...}]，省略自动生成"},
            "kind": {"type": "string", "enum": ["rotate", "explode"], "description": "默认驱动类型"},
            "frames": {"type": "integer", "description": "帧数，默认 24"},
            "check_every": {"type": "integer"}, "size": {"type": "integer", "description": "GIF 边长像素，默认 420"},
            "duration": {"type": "integer", "description": "每帧时长 ms，默认 80"},
            "yaw": {"type": "number"}, "pitch": {"type": "number"},
        }, ["project_id"]),
        "fn": tool_motion_simulate,
    },
    {
        "name": "collab_members",
        "description": "查看项目实时协同（WebSocket /api/projects/{id}/collab）当前在线成员及所在页签。",
        "inputSchema": _schema({"project_id": S_PROJECT_ID}, ["project_id"]),
        "fn": tool_collab_members,
    },
    {
        "name": "sheet_forming_check",
        "description": "钣金成形工艺校核：根据板厚与特征（百叶窗 louvers、桥形冲压 bridges、PEM 压铆螺母/螺柱 pem、沉孔 countersinks、撕裂口 reliefs、折边 hems）检查最小边距、最小板厚、孔距等可制造性并给出风险项。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "thickness": {"type": "number", "description": "板厚 mm，默认 1.5"},
            "material": {"type": "string"},
            "louvers": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
            "bridges": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
            "pem": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
            "countersinks": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
            "reliefs": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
            "hems": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
        }, ["project_id"]),
        "fn": tool_sheet_forming_check,
    },
    {
        "name": "sheet_unfold",
        "description": "钣金折弯展开：按板厚、折弯半径与 K 因子把折弯表展开为平板尺寸/折弯线数据并生成展开 SVG，返回展开表与总线长。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "table": {"type": "object", "additionalProperties": True, "description": "折弯表（thickness/k_factor/bends 等）；省略自动从项目参数推断"},
        }, ["project_id"]),
        "fn": tool_sheet_unfold,
    },
    {
        "name": "design_agent",
        "description": "自主设计 Agent：给定自然语言设计目标，多轮“生成代码→沙盒运行→看结果/报错→修正”，直到模型可构建，返回最佳代码、diff、指标摘要与预览；apply=true 提交为新版本。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "goal": {"type": "string", "description": "设计目标（≤1000 字）"},
            "max_rounds": {"type": "integer", "description": "最大轮数 1~5，默认 3"},
            "apply": {"type": "boolean", "description": "true 时把结果提交为新版本"},
        }, ["project_id", "goal"]),
        "fn": tool_design_agent,
    },
]
_TOOL_MAP = {t["name"]: t for t in TOOLS}


# ─────────────────────────── JSON-RPC 分发 ───────────────────────────

def _result(rid, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(msg: dict) -> dict | None:
    method = msg.get("method")
    rid = msg.get("id")
    is_notification = "id" not in msg
    params = msg.get("params") or {}
    if method == "initialize":
        pv = params.get("protocolVersion") or PROTOCOL_VERSION
        return _result(rid, {
            "protocolVersion": pv if isinstance(pv, str) else PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": "Owl-cad 参数化 3D 建模：list_templates → create_project_from_template → update_project_params → get_analysis / get_quote / export_file；高级编辑：get_features / edit_feature / insert_feature / set_variable / compare_configs / mesh_analyze；工艺深化：dfm_mold_analysis / print_orientation / print_slice / nest_layout / cam_toolpath / list_stdparts / build_stdpart / tolerance_stack / fea_static / topology_optimize / lattice_fill / ecad_parse / ecad_analyze / import_2d_sketch / image_to_model / drawing_adv / motion_simulate / collab_members / sheet_forming_check / sheet_unfold / design_agent。",
        })
    if is_notification:
        return None
    if method == "ping":
        return _result(rid, {})
    if method == "tools/list":
        return _result(rid, {"tools": [{k: t[k] for k in ("name", "description", "inputSchema")} for t in TOOLS]})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        tool = _TOOL_MAP.get(name)
        if tool is None:
            return _error(rid, -32602, "未知工具：%s" % name)
        if not isinstance(args, dict):
            return _error(rid, -32602, "arguments 必须是对象")
        try:
            data = tool["fn"](args)
            try:
                text = json.dumps(data, ensure_ascii=False, indent=1)
            except Exception:
                text = str(data)
            return _result(rid, {"content": [{"type": "text", "text": text}], "isError": False})
        except OwlError as e:
            return _result(rid, {"content": [{"type": "text", "text": "错误：%s" % e}], "isError": True})
        except Exception as e:  # noqa: BLE001
            return _result(rid, {"content": [{"type": "text", "text": "内部错误：%s: %s" % (type(e).__name__, e)}], "isError": True})
    if method in ("resources/list", "prompts/list"):
        return _result(rid, {"resources": []} if method == "resources/list" else {"prompts": []})
    return _error(rid, -32601, "Method not found: %s" % method)


def _read_message(stdin) -> dict | None:
    """同时兼容换行分隔 JSON 与 LSP 风格 Content-Length 头。"""
    line = stdin.readline()
    if not line:
        return None
    s = line.strip()
    if not s:
        return {"__skip__": True}
    if s.lower().startswith(b"content-length:"):
        try:
            length = int(s.split(b":", 1)[1].strip())
        except ValueError:
            return None
        while True:
            h = stdin.readline()
            if not h or h in (b"\r\n", b"\n"):
                break
        body = stdin.read(length) if hasattr(stdin, "read") else b""
        try:
            return json.loads(body.decode("utf-8"))
        except Exception:
            return None
    try:
        return json.loads(s)
    except Exception:
        return None


def serve() -> None:
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    while True:
        msg = _read_message(stdin)
        if msg is None:
            break
        if msg.get("__skip__"):
            continue
        if not isinstance(msg, dict):
            continue
        resp = handle(msg)
        if resp is None:
            continue
        out = (json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8")
        stdout.write(out)
        stdout.flush()


def selftest() -> int:
    print("Owl-cad MCP Server %s → %s" % (SERVER_VERSION, CLIENT.base))
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    print("initialize:", r["result"]["serverInfo"])
    r = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    print("tools (%d): %s" % (len(r["result"]["tools"]), ", ".join(t["name"] for t in r["result"]["tools"])))
    try:
        r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_projects", "arguments": {}}})
        print("list_projects:", r["result"]["content"][0]["text"][:400])
        return 0 if not r["result"].get("isError") else 1
    except Exception as e:  # noqa: BLE001
        print("连接失败：", e)
        return 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    serve()
