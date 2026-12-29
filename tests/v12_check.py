# -*- coding: utf-8 -*-
"""v1.2 新功能接口测试：校核计算器 / 报价单导出 / 标准件模板 / .owlpack 模板包 /
STEP·STL 模型导入 / Webhook。"""
import base64
import hashlib
import hmac
import io
import json
import os
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp(prefix="cadforge_v12_")
os.environ["CADFORGE_DATA_DIR"] = TMP
os.environ.pop("CADFORGE_AI_URL", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

FAILS = []


def check(cond, msg):
    if cond:
        print("  ok  -", msg)
    else:
        print("  FAIL-", msg)
        FAILS.append(msg)


def auth(tok):
    return {"Authorization": "Bearer " + tok}


class _Hook(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        _Hook.received.append({
            "path": self.path, "body": body,
            "event": self.headers.get("X-OwlCAD-Event"),
            "signature": self.headers.get("X-OwlCAD-Signature"),
        })
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):  # noqa: A002
        pass


def main():
    with TestClient(app) as c:
        import app.config as _cfg
        _cfg.load_ai_config = lambda: {"url": "", "api_key": ""}
        r = c.get("/api/health")
        check(r.status_code == 200 and r.json()["version"] == "1.5.0", "health version 1.5.0: %s" % r.json().get("version"))
        r = c.post("/api/auth/register", json={"username": "alice", "password": "secret123"})
        ta = r.json()["token"]
        r = c.post("/api/auth/register", json={"username": "bob", "password": "secret456"})
        tb = r.json()["token"]

        # ── 选型校核计算器 ──
        check(c.get("/api/calc").status_code == 401, "calc list requires auth")
        r = c.get("/api/calc", headers=auth(ta))
        cj = r.json()
        keys = [x["key"] for x in cj.get("calculators", [])]
        check(r.status_code == 200 and len(keys) == 6 and "bearing_life" in keys and "gear_check" in keys and cj.get("disclaimer"),
              "calc list: %s" % keys)
        check(all(x.get("inputs") and x.get("name") and x.get("group") for x in cj["calculators"]), "calc schemas present")
        for k in keys:
            r = c.post("/api/calc/%s" % k, headers=auth(ta), json={})
            j = r.json()
            check(r.status_code == 200 and j.get("verdict", {}).get("level") == "ok" and j.get("summary") and len(j.get("steps") or []) >= 2,
                  "calc %s default -> ok (%s)" % (k, j.get("verdict", {}).get("text", "")[:30]))
        r = c.post("/api/calc/gear_check", headers=auth(ta), json={"inputs": {"b": 4, "T": 200}})
        check(r.status_code == 200 and r.json()["verdict"]["level"] == "bad", "calc gear overloaded -> bad")
        r = c.post("/api/calc/bearing_life", headers=auth(ta), json={"inputs": {"C": 9000}})
        check(r.status_code == 200 and r.json()["verdict"]["level"] == "bad", "calc bearing short life -> bad")
        r = c.post("/api/calc/nope", headers=auth(ta), json={})
        check(r.status_code == 404, "calc unknown 404")
        r = c.post("/api/calc/bolt_torque", headers=auth(ta), json={"inputs": {"size": "M10", "cls": "8.8"}})
        check(r.status_code == 200 and r.json().get("inputs", {}).get("size") == "M10", "calc bolt echo inputs")

        # ── 标准件模板扩充到 40 ──
        r = c.get("/api/templates", headers=auth(ta))
        tids = [t["id"] for t in r.json()["templates"]]
        new10 = ["mech_hinge", "mech_leveling_foot", "mech_handle_u", "mech_timing_pulley", "mech_circlip",
                 "mech_tnut", "mech_standoff", "mech_rack", "mech_knob", "mech_taper_pin"]
        check(len(tids) == 40 and all(t in tids for t in new10), "templates total=%d new10 ok=%s" % (len(tids), all(t in tids for t in new10)))
        for tid in ("mech_taper_pin", "mech_circlip", "mech_tnut"):
            r = c.post("/api/projects/from-template", headers=auth(ta), json={"template_id": tid, "params": {}})
            ok = r.status_code == 200 and r.json()["meta"]["volume"] > 0
            check(ok, "template %s builds project (v=%s)" % (tid, r.json().get("meta", {}).get("volume") if r.status_code == 200 else r.text[:120]))

        # ── 项目 + 报价单导出 ──
        r = c.post("/api/projects/from-template", headers=auth(ta), json={"template_id": "sm_box", "name": "报价测试盒", "params": {}})
        pj = r.json()
        pid = pj["id"]
        v1 = pj["current"]["version"] if r.status_code == 200 else 1
        check(r.status_code == 200 and pj["current"].get("quote_csv_url") and pj["current"].get("quote_pdf_url"), "version payload has quote urls")

        r = c.get("/api/projects/%s/versions/%d/quote.csv?material=abs&process=fdm&infill=20&batch=500" % (pid, v1), headers=auth(ta))
        txt = r.content.decode("utf-8-sig")
        check(r.status_code == 200 and r.content[:3] == b"\xef\xbb\xbf" and "attachment" in r.headers.get("content-disposition", "")
              and "报价单" in txt and "报价测试盒" in txt and "单件报价" in txt and "件合计" in txt and "免责声明" in txt,
              "quote.csv ok rows=%d" % len(txt.splitlines()))
        check(c.get("/api/projects/%s/versions/%d/quote.csv" % (pid, v1), headers=auth(tb)).status_code == 404, "bob cannot download quote.csv")
        r = c.get("/api/projects/%s/analysis?material=abs&process=fdm&infill=20&batch=500" % pid, headers=auth(ta))
        an = r.json()
        est = (an.get("estimate") or {})
        check(r.status_code == 200 and est.get("cost") and est.get("material"), "analysis estimate available")

        r = c.get("/api/projects/%s/versions/%d/quote.pdf?material=abs&process=fdm&infill=25&batch=1000" % (pid, v1), headers=auth(ta))
        check(r.status_code == 200 and r.content[:4] == b"%PDF" and "pdf" in r.headers.get("content-type", "")
              and "attachment" in r.headers.get("content-disposition", ""),
              "quote.pdf ok len=%d" % len(r.content))
        check(c.get("/api/projects/%s/versions/%d/quote.pdf" % (pid, v1), headers=auth(tb)).status_code == 404, "bob cannot download quote.pdf")

        r = c.get("/api/projects/%s/versions/%d/package.zip?material=abs&process=fdm&infill=25&batch=1000" % (pid, v1), headers=auth(ta))
        names = zipfile.ZipFile(io.BytesIO(r.content)).namelist() if r.status_code == 200 and r.content[:2] == b"PK" else []
        check("quote.csv" in names and "quote.pdf" in names and "bom.csv" in names and "model.stl" in names,
              "package.zip entries include quote: %s" % names)

        # ── .owlpack 模板包导出 / 导入 ──
        code_a = "from build123d import *\nL = 30.0  # 长度\nW = 20.0  # 宽度\nresult = Box(L, W, 10)\n"
        code_b = "from build123d import *\nD = 25.0  # 直径\nresult = Cylinder(D / 2, 12)\n"
        r = c.post("/api/user-templates", headers=auth(ta), json={"name": "模板A", "category": "general", "code": code_a})
        check(r.status_code == 200, "alice creates template A")
        r = c.get("/api/user-templates/export?download=1", headers=auth(ta))
        pack = None
        try:
            pack = r.json()
        except Exception:  # noqa: BLE001
            pack = None
        check(r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "") and ".owlpack" in r.headers.get("content-disposition", "")
              and pack is not None and pack.get("format") == "owlpack" and len(pack.get("templates") or []) == 1,
              "owlpack export: %s" % r.status_code)
        r = c.get("/api/user-templates/export", headers=auth(tb))
        check(r.status_code == 200 and len(r.json().get("templates") or []) == 0, "bob export empty")

        pack2 = {
            "format": "owlpack", "format_version": 1,
            "templates": [
                {"name": "模板A", "category": "general", "description": "dup", "code": code_a},
                {"name": "模板B", "category": "mechanical", "description": "圆柱", "code": code_b},
                {"name": "模板C", "category": "general", "code": "from build123d import *\nresult = Box(5, 5, 5)\n"},
                {"name": "模板D", "category": "nonsense", "code": "from build123d import *\nH = 12.0  # 高度\nresult = Box(10, 10, H)\n"},
                "not-a-dict",
            ],
        }
        r = c.post("/api/user-templates/import", headers=auth(ta), json={"data_b64": base64.b64encode(json.dumps(pack2, ensure_ascii=False).encode("utf-8")).decode("ascii")})
        ij = r.json()
        check(r.status_code == 200 and ij.get("imported") == 2 and len(ij.get("skipped") or []) == 3,
              "owlpack import alice: imported=%s skipped=%s" % (ij.get("imported"), len(ij.get("skipped") or [])))
        check(any(t["name"] == "模板B" and t["category"] == "mechanical" for t in ij.get("templates", [])), "owlpack imported template B")
        r = c.post("/api/user-templates/import", headers=auth(ta), json={"data_b64": base64.b64encode(json.dumps(pack2, ensure_ascii=False).encode("utf-8")).decode("ascii")})
        check(r.status_code == 200 and r.json().get("imported") == 0 and len(r.json().get("skipped") or []) == 5, "owlpack re-import all skipped")
        r = c.post("/api/user-templates/import", headers=auth(tb), json={"format": "owlpack", "templates": pack2["templates"][:1]})
        check(r.status_code == 200 and r.json().get("imported") == 1, "bob imports pack (user isolation)")
        r = c.post("/api/user-templates/import", headers=auth(ta), json={"format": "zip", "templates": []})
        check(r.status_code == 400, "owlpack wrong format 400")
        r = c.post("/api/user-templates/import", headers=auth(ta), json={"format": "owlpack", "templates": []})
        check(r.status_code == 400, "owlpack empty 400")

        # ── 导入外部模型 STEP / STL ──
        step_bytes = c.get("/api/projects/%s/versions/%d/model.step" % (pid, v1), headers=auth(ta)).content
        stl_bytes = c.get("/api/projects/%s/versions/%d/model.stl" % (pid, v1), headers=auth(ta)).content
        check(step_bytes[:20].find(b"ISO-10303") >= 0 and len(stl_bytes) > 100, "source model files fetched")

        r = c.post("/api/projects/import-model", headers=auth(ta), json={
            "filename": "外部外壳.step", "data_b64": base64.b64encode(step_bytes).decode("ascii"),
            "name": "导入STEP外壳", "category": "mechanical"})
        sj = r.json() if r.status_code == 200 else {}
        sp = sj.get("project") or {}
        check(r.status_code == 200 and sp.get("name") == "导入STEP外壳" and sp["meta"].get("imported") and sp["meta"].get("import_format") == "step"
              and sp["current"]["source"] == "import" and sp["current"]["files"]["stl"] and sp["current"]["files"]["step"]
              and abs(sp["meta"]["bbox"][0] - pj["meta"]["bbox"][0]) < 0.5,
              "import STEP: %s %s" % (r.status_code, (sp.get("meta") or {}).get("bbox")))
        spid = sp.get("id", "")
        if spid:
            check(c.get("/api/projects/%s/versions/1/model.stl" % spid, headers=auth(ta)).status_code == 200, "imported STEP has model.stl")
            check(c.get("/api/projects/%s/versions/1/quote.csv" % spid, headers=auth(ta)).status_code == 200, "imported STEP supports quote")
            check(c.get("/api/projects/%s" % spid, headers=auth(tb)).status_code == 404, "bob cannot see imported project")
            r = c.get("/api/activity?kind=import", headers=auth(ta))
            check(r.status_code == 200 and any(a.get("project_id") == spid for a in r.json().get("activities", [])), "import STEP logged")

        r = c.post("/api/projects/import-model", headers=auth(ta), json={
            "filename": "part.stl", "data_b64": base64.b64encode(stl_bytes).decode("ascii"), "name": "导入STL零件"})
        tj = r.json() if r.status_code == 200 else {}
        tp = tj.get("project") or {}
        check(r.status_code == 200 and tp["meta"].get("import_format") == "stl" and tp["meta"].get("triangles", 0) > 0
              and tp["current"]["files"]["stl"] and not tp["current"]["files"]["step"]
              and abs(tp["meta"]["bbox"][0] - pj["meta"]["bbox"][0]) < 0.5
              and abs(tp["meta"]["volume"] - pj["meta"]["volume"]) / max(1.0, pj["meta"]["volume"]) < 0.02,
              "import STL: %s bbox=%s vol=%s" % (r.status_code, (tp.get("meta") or {}).get("bbox"), (tp.get("meta") or {}).get("volume")))
        if tp.get("id"):
            check(c.get("/api/projects/%s/versions/1/model.stl" % tp["id"], headers=auth(ta)).status_code == 200, "imported STL served back")

        r = c.post("/api/projects/import-model", headers=auth(ta), json={"filename": "a.txt", "data_b64": base64.b64encode(b"hello").decode()})
        check(r.status_code == 400, "import-model rejects unsupported extension")
        r = c.post("/api/projects/import-model", headers=auth(ta), json={"filename": "fake.step", "data_b64": base64.b64encode(b"not a step file").decode()})
        check(r.status_code == 400, "import-model rejects invalid STEP content")
        r = c.post("/api/projects/import-model", headers=auth(ta), json={"filename": "bad.stl", "data_b64": base64.b64encode(b"garbage stl").decode()})
        check(r.status_code == 400, "import-model rejects invalid STL content")
        r = c.post("/api/projects/import-model", headers=auth(ta), json={"filename": "x.stl", "data_b64": "!!!notbase64"})
        check(r.status_code == 400, "import-model rejects bad base64")
        r = c.post("/api/projects/%s/import-model" % pid, headers=auth(ta), json={"filename": "x.stl", "data_b64": ""})
        check(r.status_code in (400, 404, 405), "import-model requires file")

        # ── Webhook ──
        srv = HTTPServer(("127.0.0.1", 0), _Hook)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            _Hook.received.clear()
            r = c.get("/api/webhooks", headers=auth(ta))
            check(r.status_code == 200 and r.json()["webhooks"] == [], "webhooks list empty")
            r = c.post("/api/webhooks", headers=auth(ta), json={"url": "ftp://example.com/hook"})
            check(r.status_code == 400, "webhook rejects non-http url")
            r = c.post("/api/webhooks", headers=auth(ta), json={
                "url": "http://127.0.0.1:%d/hook" % port, "events": "*", "secret": "s3cret"})
            wh = r.json().get("webhook") or {}
            check(r.status_code == 200 and wh.get("secret_set") is True and wh.get("enabled") is True, "webhook created")
            wid = wh.get("id")
            r = c.post("/api/webhooks/%s/test" % wid, headers=auth(ta))
            check(r.status_code == 200 and r.json().get("ok") is True and r.json().get("status") == 200, "webhook test delivery: %s" % r.json())
            time.sleep(0.2)
            got = list(_Hook.received)
            sig_ok = False
            if got:
                want = "sha256=" + hmac.new(b"s3cret", got[0]["body"], hashlib.sha256).hexdigest()
                sig_ok = got[0]["signature"] == want and got[0]["event"] == "activity"
            check(len(got) >= 1 and json.loads(got[0]["body"]).get("event") == "test" and sig_ok, "webhook test payload + HMAC signature")
            _Hook.received.clear()

            # 触发一条活动日志 → 后台推送
            c.patch("/api/projects/%s" % pid, headers=auth(ta), json={})
            c.post("/api/user-templates", headers=auth(ta), json={"name": "触发日志模板", "code": "from build123d import *\nK = 8.0  # 边长\nresult = Box(K, K, K)\n"})
            deadline = time.time() + 4
            act_hit = None
            while time.time() < deadline:
                for it in list(_Hook.received):
                    try:
                        p = json.loads(it["body"])
                    except Exception:  # noqa: BLE001
                        continue
                    if p.get("event") == "activity" and p.get("kind") == "template":
                        act_hit = p
                        break
                if act_hit:
                    break
                time.sleep(0.1)
            check(act_hit is not None and "触发日志模板" in (act_hit or {}).get("text", ""), "webhook activity push: %s" % (act_hit or {}).get("kind"))

            # 事件过滤：只订阅 create 则 template 不推送
            c.delete("/api/webhooks/%s" % wid, headers=auth(ta))
            r = c.post("/api/webhooks", headers=auth(ta), json={"url": "http://127.0.0.1:%d/hook" % port, "events": "share"})
            wid2 = (r.json().get("webhook") or {}).get("id")
            _Hook.received.clear()
            c.post("/api/user-templates", headers=auth(ta), json={"name": "过滤测试", "code": "from build123d import *\nK = 9.0  # 边长\nresult = Box(K, K, K)\n"})
            time.sleep(0.6)
            check(len(_Hook.received) == 0, "webhook event filter suppresses unmatched kinds")
            check(c.delete("/api/webhooks/%s" % wid2, headers=auth(tb)).status_code == 404, "bob cannot delete alice webhook")
            r = c.delete("/api/webhooks/%s" % wid2, headers=auth(ta))
            check(r.status_code == 200 and c.get("/api/webhooks", headers=auth(ta)).json()["webhooks"] == [], "webhook deleted")
        finally:
            srv.shutdown()

    print()
    print("FAILS:", len(FAILS))
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
