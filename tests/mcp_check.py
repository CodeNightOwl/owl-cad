# -*- coding: utf-8 -*-
"""MCP Server 端到端测试：启动临时后端 + stdio JSON-RPC 驱动 mcp_server.py。"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="cadforge_mcp_")
FAILS = []


def check(cond, msg):
    if cond:
        print("  ok  -", msg)
    else:
        print("  FAIL-", msg)
        FAILS.append(msg)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def http(method, url, body=None, token=""):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=30) as r:
        return json.loads(r.read().decode())


class McpProc:
    def __init__(self, base, token="", user="", pwd=""):
        env = dict(os.environ)
        env.update({"PYTHONIOENCODING": "utf-8", "OWLCAD_BASE": base, "OWLCAD_TOKEN": token})
        if user:
            env["OWLCAD_USERNAME"] = user
            env["OWLCAD_PASSWORD"] = pwd
        self.p = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "mcp_server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        )
        self.n = 0

    def send(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        if not line:
            err = self.p.stderr.read().decode("utf-8", "replace")
            raise RuntimeError("MCP 进程无响应: " + err[:500])
        return json.loads(line.decode("utf-8"))

    def call(self, name, args=None):
        r = self.send("tools/call", {"name": name, "arguments": args or {}})
        res = r.get("result") or {}
        text = ((res.get("content") or [{}])[0]).get("text", "")
        data = None
        if not res.get("isError"):
            try:
                data = json.loads(text)
            except Exception:
                data = None
        return res.get("isError", False), data, text

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=8)
        except Exception:
            self.p.kill()


def main():
    port = free_port()
    base = "http://127.0.0.1:%d" % port
    env = dict(os.environ)
    env["CADFORGE_DATA_DIR"] = TMP
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("CADFORGE_AI_URL", None)
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=os.path.join(ROOT, "backend"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        ok = False
        for _ in range(80):
            try:
                if http("GET", base + "/api/health").get("ok"):
                    ok = True
                    break
            except Exception:
                time.sleep(0.25)
        check(ok, "temporary backend started on port %d" % port)
        if not ok:
            return
        reg = http("POST", base + "/api/auth/register", {"username": "mcpuser", "password": "secret123"})
        tok = reg["token"]

        m = McpProc(base, user="mcpuser", pwd="secret123")
        r = m.send("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
        check(r.get("result", {}).get("serverInfo", {}).get("name") == "owl-cad" and "tools" in r.get("result", {}).get("capabilities", {}),
              "initialize ok")
        m.send("notifications/initialized", {}, notify=True)
        r = m.send("ping")
        check(r.get("result") == {}, "ping ok")
        r = m.send("tools/list", {})
        names = [t["name"] for t in r["result"]["tools"]]
        need = ["list_templates", "create_project_from_template", "update_project_params", "get_analysis",
                "get_quote", "export_file", "list_calculators", "run_calculator", "import_model"]
        need += ["get_features", "edit_feature", "insert_feature", "pick_operation", "direct_op", "preview_code",
                 "apply_code", "list_variables", "set_variable", "list_configs", "compare_configs", "mesh_analyze",
                 "mesh_process", "list_branches"]
        check(all(n in names for n in need) and len(names) == 30, "tools/list (%d): %s" % (len(names), names))

        err, data, _ = m.call("list_templates")
        check(not err and data and data["count"] == 40, "list_templates count 40")

        err, data, _ = m.call("run_calculator", {"key": "bearing_life"})
        check(not err and data.get("verdict", {}).get("level") == "ok" and data.get("summary"), "run_calculator bearing_life ok")
        err, data, _ = m.call("run_calculator", {"key": "nope"})
        check(err, "run_calculator unknown -> isError")
        err, data, _ = m.call("run_calculator", {})
        check(err, "run_calculator missing key -> isError")

        err, data, _ = m.call("create_project_from_template", {"template_id": "mech_standoff", "name": "MCP 隔离柱", "params": {}})
        check(not err and data["project"]["id"] and data["project"]["volume_mm3"] > 0, "create_project_from_template")
        pid = data["project"]["id"] if data else ""

        err, data, _ = m.call("list_projects")
        check(not err and data["count"] == 1 and data["projects"][0]["name"] == "MCP 隔离柱", "list_projects")

        err, data, _ = m.call("get_project_params", {"project_id": pid})
        params = (data or {}).get("params") or []
        check(not err and len(params) > 0, "get_project_params (%d)" % len(params))
        if params:
            p0 = params[0]
            old = float(p0["value"])
            nv = old + max(float(p0.get("step") or 1), 1)
            if p0.get("max") is not None and nv > float(p0["max"]):
                nv = old - max(float(p0.get("step") or 1), 1)
            err, data, _ = m.call("update_project_params", {"project_id": pid, "params": {p0["name"]: nv}, "note": "MCP 调参"})
            check(not err and data.get("changed") and data.get("version", {}).get("version") == 2, "update_project_params -> v2")

        err, data, _ = m.call("get_project", {"project_id": pid})
        check(not err and data.get("current_version") == 2 and len(data.get("versions", [])) == 2, "get_project versions=2")

        err, data, _ = m.call("get_analysis", {"project_id": pid, "material": "al6061", "process": "cnc"})
        check(not err and data.get("score") is not None and data["estimate"]["cost"].get("total") is not None, "get_analysis")

        err, data, _ = m.call("get_quote", {"project_id": pid, "material": "al6061", "process": "cnc"})
        check(not err and data.get("csv") and "报价" in data["csv"], "get_quote csv")

        out_step = os.path.join(TMP, "mcp_out", "part.step")
        err, data, _ = m.call("export_file", {"project_id": pid, "kind": "step", "out_path": out_step})
        check(not err and data.get("bytes", 0) > 1000 and os.path.isfile(out_step), "export_file step")

        err, data, _ = m.call("import_model", {"path": out_step, "name": "MCP 导入件", "category": "mechanical"})
        check(not err and data["project"]["name"] == "MCP 导入件" and data["project"]["volume_mm3"] > 0, "import_model step")

        # ── v1.3 高级编辑工具 ──
        box_code = "from build123d import *\nHEIGHT = 10  # 高度\nresult = Box(60, 40, HEIGHT)\n"
        err, data, _ = m.call("preview_code", {"project_id": pid, "code": box_code})
        check(not err and data["preview"]["meta"]["bbox"] == [60.0, 40.0, 10.0] and data["preview"]["meta"]["volume_cm3"] == 24.0,
              "preview_code box: %s" % (data,))
        err, data, _ = m.call("apply_code", {"project_id": pid, "code": box_code, "note": "MCP 代码"})
        check(not err and data.get("version", {}).get("version") == 3 and len(data.get("features") or []) >= 1, "apply_code -> v3")
        err, data, _ = m.call("get_features", {"project_id": pid})
        feats = (data or {}).get("features") or []
        boxf = next((f for f in feats if f.get("call") == "Box"), None)
        check(not err and boxf and len(boxf["numeric"]) == 2, "get_features parsed Box: %s" % feats)
        err, data, _ = m.call("edit_feature", {"project_id": pid, "line": boxf["line"], "values": {"n1": 50}, "preview": True})
        check(not err and data.get("preview", {}).get("meta", {}).get("bbox", [0, 0, 0])[1] == 50, "edit_feature preview: %s" % (data,))
        err, data, _ = m.call("insert_feature", {"project_id": pid, "kind": "hole", "after_line": boxf["line"],
                                                  "params": {"d": 6, "depth": 12, "x": 0, "y": 0, "z": -1}, "preview": True})
        check(not err and data.get("preview", {}).get("meta", {}).get("volume_cm3", 99) < 24.0, "insert_feature hole preview")
        err, data, _ = m.call("pick_operation", {"project_id": pid, "kind": "fillet", "pick": {"type": "edge", "center": [30, 20, 0]},
                                                  "params": {"radius": 2, "tol": 1.5}, "preview": True})
        check(not err and data.get("preview", {}).get("token"), "pick_operation fillet preview: %s" % (data if err else "",))
        err, data, dtext = m.call("direct_op", {"project_id": pid, "op": "boolean_cylinder",
                                                "params": {"d": 6, "h": 20, "x": 15, "y": 15, "z": 0}, "preview": True})
        check(not err and data.get("preview", {}).get("meta", {}).get("volume_cm3", 99) < 24.0, "direct_op boolean preview: %s" % (data.get("preview", {}).get("meta") if not err else dtext[:160]))
        err, data, _ = m.call("list_variables", {"project_id": pid})
        check(not err and any(v["name"] == "HEIGHT" and v["value"] == 10 for v in data.get("variables", [])), "list_variables HEIGHT=10")
        err, data, _ = m.call("set_variable", {"project_id": pid, "name": "HEIGHT", "expr": "12", "preview": True})
        check(not err and data.get("value") == 12 and data["preview"]["meta"]["bbox"][2] == 12, "set_variable preview HEIGHT=12")
        err, data, _ = m.call("set_variable", {"project_id": pid, "name": "NOPE", "expr": "1"})
        check(err, "set_variable unknown variable -> isError")
        err, data, _ = m.call("list_configs", {"project_id": pid})
        check(not err and isinstance(data.get("schema"), list) and data.get("configs") == [], "list_configs empty schema")
        err, data, _ = m.call("compare_configs", {"project_id": pid})
        check(not err and data.get("columns") == [] and "metric_rows" in data, "compare_configs empty")
        err, data, _ = m.call("list_branches", {"project_id": pid})
        check(not err and any(b["name"] == "main" and b["is_default"] for b in data.get("branches", [])), "list_branches main auto")
        err, data, _ = m.call("mesh_analyze", {"project_id": pid})
        check(not err and data.get("watertight") and data.get("triangles", 0) > 10 and isinstance(data.get("wall"), dict), "mesh_analyze watertight")
        err, data, _ = m.call("mesh_process", {"project_id": pid, "ops": ["repair", "simplify", "orient", "bed"], "simplify_ratio": 0.5})
        check(not err and data.get("result", {}).get("watertight") and data["result"]["triangles"] <= data["processed"]["before"]
              and data["processed"].get("token"), "mesh_process watertight & on bed: %s" % (data.get("result", {}).get("triangles"),))
        err, data, _ = m.call("mesh_process", {"project_id": pid, "ops": []})
        check(err, "mesh_process empty ops -> isError")

        r = m.send("tools/call", {"name": "no_such_tool", "arguments": {}})
        check(r.get("error", {}).get("code") == -32602, "unknown tool -> -32602")
        r = m.send("no/such/method", {})
        check(r.get("error", {}).get("code") == -32601, "unknown method -> -32601")

        # 错误参数
        err, _, text = m.call("update_project_params", {"project_id": pid, "params": {}})
        check(err and "params" in text, "invalid params -> isError")
        m.close()

        # Token 鉴权路径
        tk = http("POST", base + "/api/tokens", {"name": "mcp"}, token=tok)["token"]
        m2 = McpProc(base, token=tk)
        m2.send("initialize", {})
        err, data, _ = m2.call("list_projects")
        check(not err and data["count"] == 2, "token auth list_projects count=2")
        m2.close()
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=8)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
    print("FAILS:", len(FAILS))
    sys.exit(1 if FAILS else 0)
