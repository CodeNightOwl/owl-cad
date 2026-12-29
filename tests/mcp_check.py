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
        need += ["dfm_mold_analysis", "print_orientation", "print_slice", "nest_layout", "cam_toolpath", "list_stdparts",
                 "build_stdpart", "tolerance_stack", "fea_materials", "fea_static", "topology_optimize", "lattice_fill",
                 "ecad_parse", "ecad_analyze", "import_2d_sketch", "image_to_model", "drawing_adv", "motion_simulate",
                 "collab_members", "sheet_forming_check", "sheet_unfold", "design_agent"]
        check(all(n in names for n in need) and len(names) == 52, "tools/list (%d): %s" % (len(names), names))
        check(len(set(names)) == len(names), "tools/list unique names")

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

        # ── v1.4 / v1.5 工艺深化工具 ──
        err, data, text = m.call("dfm_mold_analysis", {"project_id": pid})
        check(not err and data.get("ok") and isinstance(data.get("score"), (int, float)) and isinstance(data.get("tips"), list),
              "dfm_mold_analysis score=%s tips=%d" % ((data or {}).get("score"), len((data or {}).get("tips") or []))
              if not err else text[:160])
        err, data, text = m.call("print_orientation", {"project_id": pid, "limit": 6})
        check(not err and data.get("ok") and len(data.get("candidates") or []) >= 1 and (data.get("best") or {}).get("height", 0) > 0,
              "print_orientation candidates=%d" % len((data or {}).get("candidates") or []) if not err else text[:160])
        err, data, text = m.call("print_slice", {"project_id": pid})
        check(not err and isinstance(data, dict) and "ok" in data and ("available" in data or "reason" in data or data.get("ok")),
              "print_slice handled (ok=%s)" % ((data or {}).get("ok")) if not err else text[:160])

        # 套料 + CAM：用 ezdxf 生成一个含闭合矩形的 DXF
        dxf_text = ""
        try:
            import io
            import ezdxf
            doc = ezdxf.new("R2010")
            msp = doc.modelspace()
            msp.add_lwpolyline([(0, 0), (80, 0), (80, 50), (0, 50)], close=True)
            msp.add_lwpolyline([(100, 0), (130, 0), (130, 30), (100, 30)], close=True)
            buf = io.StringIO()
            doc.write(buf)
            dxf_text = buf.getvalue()
        except Exception as e:  # noqa: BLE001
            print("  (ezdxf unavailable: %s)" % e)
        if dxf_text:
            err, data, text = m.call("nest_layout", {"project_id": pid, "dxf_text": dxf_text, "sheet_w": 300, "sheet_h": 200, "qty": 2})
            res = (data or {}).get("result") or {}
            sheets = res.get("sheets") or []
            check(not err and data.get("ok") and data.get("svg_url") and sheets and sheets[0].get("placed", 0) >= 1,
                  "nest_layout sheets=%d util=%s" % (len(sheets), (data or {}).get("result", {}).get("utilization"))
                  if not err else text[:160])
            err, data, text = m.call("cam_toolpath", {"project_id": pid, "source": "nest", "tool_d": 3.175, "depth": 3, "stepdown": 1.5})
            check(not err and data.get("ok") and data.get("nc_url") and "G0" in (data.get("gcode_head") or "") and data.get("info"),
                  "cam_toolpath nc_url=%s" % ((data or {}).get("nc_url")) if not err else text[:160])
        else:
            err, data, text = m.call("nest_layout", {"project_id": pid})
            check(err, "nest_layout missing dxf -> isError")
        err, data, _ = m.call("cam_toolpath", {"project_id": pid, "source": "version"})
        check(err or isinstance(data, dict), "cam_toolpath no flat dxf handled")

        err, data, text = m.call("list_stdparts", {"project_id": pid})
        groups = (data or {}).get("groups") or []
        check(not err and data.get("count", 0) >= 8 and any(g.get("key") == "hex_bolt" for g in groups) and groups[0].get("fields"),
              "list_stdparts groups=%d" % len(groups) if not err else text[:160])
        err, data, text = m.call("build_stdpart", {"project_id": pid, "group": "hex_bolt", "size": "M6", "length": 20})
        check(not err and data.get("ok") and ("Cylinder" in (data.get("code") or "") or "extrude" in (data.get("code") or ""))
              and data.get("spec"), "build_stdpart preview: %s" % ((data or {}).get("spec") if not err else text[:160]))
        err, data, text = m.call("build_stdpart", {"project_id": pid, "group": "bearing", "size": "608", "apply": True})
        check(not err and data.get("ok") and (data.get("version") or {}).get("version") == 4 and data.get("preview"),
              "build_stdpart apply -> v4: %s" % ((data or {}).get("version") if not err else text[:160]))
        err, data, text = m.call("build_stdpart", {"project_id": pid})
        check(err and "group" in text, "build_stdpart missing group -> isError")

        err, data, text = m.call("tolerance_stack", {"project_id": pid, "stack": {"dims": [
            {"name": "孔1", "nominal": 20.0, "plus": 0.1, "minus": 0.1, "dist": "normal"},
            {"name": "孔2", "nominal": 15.0, "plus": 0.05, "minus": 0.05, "dist": "uniform"},
            {"name": "间隙", "nominal": 5.0, "plus": 0.2, "minus": 0.1, "dist": "triangular", "sens": -1},
        ], "target": {"nominal": 0.0, "plus": 0.3, "minus": 0.3}}, "samples": 4000})
        check(not err and data.get("ok") and data.get("summary") and "wc" in data and "rss" in data and "mc" in data,
              "tolerance_stack: %s" % (str((data or {}).get("summary"))[:60] if not err else text[:160]))
        err, data, text = m.call("tolerance_stack", {"project_id": pid})
        check(err and "stack" in text, "tolerance_stack missing stack -> isError")

        err, data, text = m.call("fea_materials", {"project_id": pid})
        mats = [x.get("key") for x in ((data or {}).get("materials") or [])]
        check(not err and "pla" in mats and "steel" in mats and (data or {}).get("faces"), "fea_materials=%s" % mats)
        err, data, text = m.call("fea_static", {"project_id": pid, "material": "pla", "max_elems": 400, "force": [0, 0, -20], "version": 3})
        check(not err and data.get("ok") and data.get("max_disp", 0) > 0 and data.get("max_vm_mpa", 0) > 0
              and data.get("verdict") and "voxels" not in data and data.get("voxel_count", 0) > 0,
              "fea_static disp=%.5f vm=%.2f sf=%.2f" % ((data or {}).get("max_disp", 0), (data or {}).get("max_vm_mpa", 0), (data or {}).get("safety_factor", 0))
              if not err else text[:160])
        err, data, text = m.call("fea_static", {"project_id": pid, "material": "nope"})
        check(err, "fea_static unknown material -> isError")
        err, data, text = m.call("topology_optimize", {"project_id": pid, "vol_frac": 0.55, "max_elems": 320, "iterations": 5, "fixed": "x-", "force": [0, 0, -10], "version": 3})
        check(not err and data.get("ok") and (data.get("preview") or {}).get("stl_url") and "tris" not in (data.get("result") or {}),
              "topology_optimize solid=%s" % ((data or {}).get("result", {}).get("solid_elements") if not err else text[:160]))
        err, data, text = m.call("lattice_fill", {"project_id": pid, "kind": "gyroid", "cell": 20, "thickness": 4.0, "max_dim": 24, "version": 3})
        check(not err and data.get("ok") and (data.get("preview") or {}).get("stl_url") and "tris" not in (data.get("result") or {}),
              "lattice_fill tris=%s" % ((data or {}).get("result", {}).get("tri_count") if not err else text[:160]))

        err, data, text = m.call("ecad_parse", {"project_id": pid, "demo": True})
        check(not err and data.get("ok") and data.get("demo") and (data.get("pcb") or {}).get("board"),
              "ecad_parse demo pcb=%s" % ((data or {}).get("pcb", {}).get("summary") if not err else text[:160]))
        err, data, text = m.call("ecad_analyze", {"project_id": pid, "clearance": 0.5, "wall": 2.0})
        check(not err and data.get("ok") and isinstance(data.get("result"), dict), "ecad_analyze ok" if not err else text[:160])
        err, data, text = m.call("ecad_parse", {"project_id": pid})
        check(err and "text" in text, "ecad_parse missing text -> isError")

        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="40"><rect x="5" y="5" width="50" height="30"/></svg>'
        err, data, text = m.call("import_2d_sketch", {"project_id": pid, "kind": "svg", "text": svg, "thickness": 6, "apply": True})
        check(not err and data.get("ok") and data.get("loops", 0) >= 1 and (data.get("version") or {}).get("version") == 5 and data.get("preview"),
              "import_2d_sketch svg -> v5 loops=%s" % ((data or {}).get("loops") if not err else text[:160]))
        err, data, text = m.call("import_2d_sketch", {"project_id": pid, "kind": "svg"})
        check(err and "text" in text, "import_2d_sketch missing text -> isError")

        png = ""
        try:
            from PIL import Image as _Img
            import io as _io
            im = _Img.new("L", (32, 32), 255)
            for x in range(8, 24):
                for y in range(8, 24):
                    im.putpixel((x, y), 0)
            bio = _io.BytesIO()
            im.save(bio, format="PNG")
            import base64 as _b64
            png = _b64.b64encode(bio.getvalue()).decode("ascii")
        except Exception as e:  # noqa: BLE001
            print("  (PIL unavailable: %s)" % e)
        if png:
            err, data, text = m.call("image_to_model", {"project_id": pid, "image": png, "mode": "plate", "width_mm": 40, "max_height": 2})
            check(not err and data.get("ok") and (data.get("preview") or {}).get("stl_url") and data.get("info"),
                  "image_to_model preview: %s" % ((data or {}).get("info") if not err else text[:160]))
        err, data, text = m.call("image_to_model", {"project_id": pid})
        check(err and "path" in text, "image_to_model missing image -> isError")

        err, data, text = m.call("drawing_adv", {"project_id": pid, "version": 3})
        check(not err and data.get("ok") and data.get("svg_url") and data.get("dxf_url") and len(data.get("pages") or []) >= 1
              and isinstance(data.get("holes"), list) and isinstance(data.get("bom"), list) and "svg" not in data,
              "drawing_adv pages=%s holes=%d" % (len((data or {}).get("pages") or []), len((data or {}).get("holes") or []))
              if not err else text[:160])

        err, data, text = m.call("collab_members", {"project_id": pid})
        check(not err and data.get("count") == 0 and data.get("members") == [], "collab_members empty")

        err, data, text = m.call("sheet_forming_check", {"project_id": pid, "thickness": 1.2,
                                                         "pem": [{"type": "M4", "sheet_t": 1.2, "edge": 4.5, "hole": 5.4, "pitch": 10}]})
        check(not err and data.get("ok") and isinstance(data.get("warnings"), list), "sheet_forming_check ok")
        err, data, text = m.call("sheet_unfold", {"project_id": pid, "table": {"thickness": 1.5, "material": "spcc", "bends": []}})
        check(not err and data.get("ok") and isinstance(data.get("unfold"), dict) and (data.get("unfold") or {}).get("blank_w")
              and data.get("svg_bytes", 0) > 100, "sheet_unfold ok")

        http("PUT", base + "/api/projects/%s/assembly" % pid, {"items": [
            {"id": "ia", "name": "底板", "project": pid, "version": 3, "x": 0, "y": 0, "z": 0},
            {"id": "ib", "name": "滑块", "project": pid, "version": 3, "x": 120, "y": 0, "z": 0},
        ], "mates": []}, token=tok)
        err, data, text = m.call("motion_simulate", {"project_id": pid, "kind": "rotate", "frames": 5, "size": 220, "duration": 100})
        check(not err and data.get("ok") and data.get("gif_url") and data.get("frames") == 5 and data.get("has_collision") is False
              and "timeline" in data, "motion_simulate rotate frames=%s coll=%s" % ((data or {}).get("frames"), (data or {}).get("has_collision"))
              if not err else text[:160])

        err, _, text = m.call("design_agent", {"project_id": pid})
        check(err and "goal" in text, "design_agent missing goal -> isError")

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
