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
SERVER_VERSION = "1.3.0"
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
    q = _pick(args, ["material", "process", "infill", "batch"])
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
        "description": "下载项目导出文件到本地路径：stl / step / dxf / flat_svg / drawing_pdf / drawing_svg / drawing_dxf / 3mf / bom / quote_csv / quote_pdf / package（全部打包 ZIP）。",
        "inputSchema": _schema({
            "project_id": S_PROJECT_ID,
            "kind": {"type": "string", "enum": list(_EXPORT_KINDS.keys())},
            "out_path": {"type": "string", "description": "本地保存路径（绝对路径或相对当前目录）"},
            "version": {"type": "integer"},
            "material": {"type": "string"},
            "process": {"type": "string"},
            "infill": {"type": "number"},
            "batch": {"type": "integer"},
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
            "instructions": "Owl-cad 参数化 3D 建模：list_templates → create_project_from_template → update_project_params → get_analysis / get_quote / export_file；高级编辑：get_features / edit_feature / insert_feature / set_variable / compare_configs / mesh_analyze。",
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
