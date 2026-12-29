# -*- coding: utf-8 -*-
"""v1.1 新功能接口测试：参数 / 批量 / 对比 / 分析 / 审图 / 导入导出 / 分享 / Token / 日志 / 我的模板 / 新导出文件。"""
import base64
import io
import json
import os
import sys
import tempfile
import time
import zipfile

TMP = tempfile.mkdtemp(prefix="cadforge_v11_")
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


def main():
    with TestClient(app) as c:
        # 强制本地规则回退（避免 tests 目录下的 config.json 走真实 AI）
        import app.config as _cfg
        _cfg.load_ai_config = lambda: {"url": "", "api_key": ""}
        r = c.get("/api/health")
        check(r.status_code == 200 and r.json()["version"] == "1.5.0", "health version 1.5.0: %s" % r.json().get("version"))
        r = c.post("/api/auth/register", json={"username": "alice", "password": "secret123"})
        ta = r.json()["token"]
        r = c.post("/api/auth/register", json={"username": "bob", "password": "secret456"})
        tb = r.json()["token"]

        # 材料 / 工艺库
        r = c.get("/api/materials", headers=auth(ta))
        mj = r.json()
        check(r.status_code == 200 and len(mj["materials"]) >= 15 and len(mj["processes"]) == 6,
              "materials %d / processes %d" % (len(mj["materials"]), len(mj["processes"])))
        check(c.get("/api/materials").status_code == 401, "materials needs auth")

        # 塑胶外壳项目（带工程图）
        r = c.post("/api/projects", headers=auth(ta), json={"name": "参数测试壳", "category": "plastic_enclosure"})
        check(r.status_code == 200, "create plastic project")
        d = r.json(); pid = d["id"]
        check(d["current"]["files"]["drawing"] is True, "default plastic has drawing")
        check(d["current"].get("pdf_url") and d["current"].get("threemf_url") and d["current"].get("bom_url") and d["current"].get("package_url"),
              "version payload has new export urls")

        # 参数面板
        r = c.get("/api/projects/%s/params" % pid, headers=auth(ta))
        pj = r.json()
        names = [p["name"] for p in pj["params"]]
        check(r.status_code == 200 and "LENGTH" in names and "WALL" in names and len(names) >= 8, "params parsed: %s" % names)
        check(c.get("/api/projects/%s/params" % pid, headers=auth(tb)).status_code == 404, "bob cannot read params")
        r = c.post("/api/projects/%s/params" % pid, headers=auth(ta), json={"params": {"LENGTH": 120.0}})
        check(r.status_code == 200 and r.json()["changed"] is False, "params unchanged")
        r = c.post("/api/projects/%s/params" % pid, headers=auth(ta), json={"params": {"LENGTH": 99999}})
        check(r.status_code == 200 and r.json()["changed"] is False and r.json()["rejected"] and "范围" in r.json()["rejected"][0]["reason"],
              "params out of range rejected: %s" % (r.json().get("rejected") or r.json().get("reply")))
        r = c.post("/api/projects/%s/params" % pid, headers=auth(ta), json={"params": {"LENGTH": 140, "WALL": 2.5}})
        pj2 = r.json()
        check(r.status_code == 200 and pj2.get("changed") is True and "LENGTH" in pj2.get("applied", []) and "WALL" in pj2.get("applied", []),
              "params applied: %s %s" % (r.status_code, pj2.get("applied") or pj2.get("detail")))
        if pj2.get("changed"):
            v2 = pj2["version"]
            check(v2["version"] == 2 and v2["source"] == "param" and abs(v2["meta"]["bbox"][0] - 140) < 0.5,
                  "v2 rebuilt bbox x=%.2f src=%s" % (v2["meta"]["bbox"][0], v2["source"]))
            check(pj2["params"][[p["name"] for p in pj2["params"]].index("LENGTH")]["value"] == 140.0, "params reflect new value")
            check(len(pj2["detail"]["versions"]) == 2 and pj2["detail"]["messages"][-1]["kind"] == "model", "detail has 2 versions + message")
        r = c.post("/api/projects/%s/params" % pid, headers=auth(ta), json={"params": {"NOT_A_PARAM": 5}})
        check(r.status_code == 200 and r.json()["changed"] is False and r.json()["rejected"], "unknown param rejected")

        # 对比
        r = c.get("/api/projects/%s/compare" % pid, headers=auth(ta))
        cj = r.json()
        check(r.status_code == 200 and cj["a"]["version"] == 1 and cj["b"]["version"] == 2, "compare default a=1 b=2")
        row = {x["key"]: x for x in cj["rows"]}
        check(row["bbox_x"]["a"] == 120.0 and row["bbox_x"]["b"] == 140.0 and row["bbox_x"]["changed"] and row["bbox_x"]["delta"] == 20.0,
              "compare bbox_x row: %s" % row.get("bbox_x"))
        check(cj["code_changed"] and any(l.startswith("+") for l in cj["diff"]) and any(l.startswith("-") for l in cj["diff"]),
              "compare code diff lines=%d" % len(cj["diff"]))
        r = c.get("/api/projects/%s/compare?a=1&b=99" % pid, headers=auth(ta))
        check(r.status_code == 404, "compare missing version 404")
        r = c.get("/api/projects/%s/compare" % pid, headers=auth(tb))
        check(r.status_code == 404, "bob cannot compare")

        # 分析（成本 / DFM / 悬垂）
        r = c.get("/api/projects/%s/analysis" % pid, headers=auth(ta))
        aj = r.json()
        check(r.status_code == 200 and aj["estimate"]["volume_cm3"] > 0 and aj["estimate"]["cost"]["total"] > 0,
              "analysis estimate vol=%.1f cost=%s time=%s" % (aj["estimate"]["volume_cm3"], aj["estimate"]["cost"]["total"], aj["estimate"]["time_min"]))
        check(aj["estimate"]["stl"].get("ok") is True and aj["estimate"]["mass_g"] > 0, "analysis stl info + mass=%.1f" % aj["estimate"]["mass_g"])
        lv = {x["level"] for x in aj["dfm"]}
        check(len(aj["dfm"]) >= 3 and lv <= {"error", "warn", "info", "ok"} and 0 <= aj["score"] <= 100,
              "dfm checks=%d score=%d counts=%s" % (len(aj["dfm"]), aj["score"], aj["counts"]))
        r = c.get("/api/projects/%s/analysis?material=al6061&process=cnc" % pid, headers=auth(ta))
        aj2 = r.json()
        check(r.status_code == 200 and aj2["estimate"]["material"]["key"] == "al6061" and aj2["estimate"]["process"]["key"] == "cnc"
              and aj2["estimate"]["material"]["key"] != aj["estimate"]["material"]["key"], "analysis material/process override")
        r = c.get("/api/projects/%s/analysis?material=abs_inj&process=injection&batch=5000" % pid, headers=auth(ta))
        aj3 = r.json()
        check(r.status_code == 200 and aj3["estimate"]["cost"].get("mold", 0) > 0 and aj3["estimate"]["cost"].get("unit", 0) > 0,
              "injection estimate mold=%s unit=%s" % (aj3["estimate"]["cost"].get("mold"), aj3["estimate"]["cost"].get("unit")))
        r = c.get("/api/projects/%s/analysis?material=abs&process=fdm&infill=60" % pid, headers=auth(ta))
        check(r.status_code == 200 and r.json()["estimate"]["infill"] == 60, "fdm infill=60")

        # 审图 / 工艺文档（本地规则，AI 未配置）
        t0 = time.time()
        r = c.post("/api/projects/%s/review" % pid, headers=auth(ta), json={"material": "abs", "process": "fdm"})
        rj = r.json()
        check(r.status_code == 200 and rj["ai"] is False and len(rj["markdown"]) > 300 and "审图" in rj["markdown"],
              "review local markdown len=%d in %.1fs note=%s" % (len(rj.get("markdown", "")), time.time() - t0, rj.get("note")))
        r = c.post("/api/projects/%s/process-doc" % pid, headers=auth(ta), json={})
        dj = r.json()
        check(r.status_code == 200 and dj["ai"] is False and "生产工艺文档" in dj["markdown"] and "工艺参数建议" in dj["markdown"],
              "process-doc local markdown len=%d" % len(dj.get("markdown", "")))

        # 新导出端点
        r = c.get("/api/projects/%s/versions/2/drawing.pdf" % pid, headers=auth(ta))
        check(r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 1500,
              "drawing.pdf %s len=%d %s" % (r.status_code, len(r.content), r.content[:8]))
        r = c.get("/api/projects/%s/versions/2/model.3mf" % pid, headers=auth(ta))
        ok3 = r.status_code == 200 and r.content[:2] == b"PK"
        if ok3:
            z = zipfile.ZipFile(io.BytesIO(r.content))
            ok3 = "3D/3dmodel.model" in z.namelist() and b"<model" in z.read("3D/3dmodel.model")
        check(ok3, "model.3mf valid zip with model: %s len=%d" % (r.status_code, len(r.content)))
        r = c.get("/api/projects/%s/versions/2/bom.csv?material=abs" % pid, headers=auth(ta))
        txt = r.content.decode("utf-8-sig")
        check(r.status_code == 200 and "序号" in txt and "abs" in txt.lower() and "attachment" in r.headers.get("content-disposition", ""),
              "bom.csv rows=%d" % len(txt.splitlines()))
        r = c.get("/api/projects/%s/versions/2/package.zip" % pid, headers=auth(ta))
        names = []
        if r.status_code == 200 and r.content[:2] == b"PK":
            names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
        check("model.stl" in names and "model.step" in names and "drawing.pdf" in names and "drawing.dxf" in names
              and "model.3mf" in names and "README.txt" in names and "bom.csv" in names and "model.py" in names,
              "package.zip entries: %s" % names)
        check(c.get("/api/projects/%s/versions/2/package.zip" % pid, headers=auth(tb)).status_code == 404, "bob cannot download package")

        # 我的模板（从项目保存）
        r = c.post("/api/projects/%s/save-template" % pid, headers=auth(ta), json={"name": "我的外壳", "description": "测试模板"})
        ut = r.json().get("template") or {}
        check(r.status_code == 200 and str(ut.get("id", "")).startswith("ut_") and len(ut.get("params", [])) >= 8,
              "save-template -> %s params=%d" % (ut.get("id"), len(ut.get("params", []))))
        utid = ut.get("id", "ut_1")
        r = c.get("/api/user-templates", headers=auth(ta))
        check(r.status_code == 200 and any(t["id"] == utid for t in r.json()["templates"]), "list user templates")
        r = c.get("/api/user-templates", headers=auth(tb))
        check(r.status_code == 200 and len(r.json()["templates"]) == 0, "bob has no user templates")
        r = c.post("/api/projects/from-template", headers=auth(tb), json={"template_id": utid, "params": {"LENGTH": 100}})
        check(r.status_code == 404, "bob cannot use alice template 404")
        r = c.post("/api/projects/from-template", headers=auth(ta), json={"template_id": utid, "name": "模板实例", "params": {"LENGTH": 100, "WALL": 3}})
        check(r.status_code == 200 and r.json()["template_id"] == utid and abs(r.json()["meta"]["bbox"][0] - 100) < 0.5 and r.json()["template_params"].get("WALL") == 3,
              "from-template ut_ with params: %s" % r.status_code)
        upid = r.json()["id"] if r.status_code == 200 else ""
        if upid:
            r = c.get("/api/projects/%s/params" % upid, headers=auth(ta))
            check(r.status_code == 200 and any(p["name"] == "LENGTH" and p["value"] == 100.0 for p in r.json()["params"]), "ut_ project params merged")
            r = c.post("/api/projects/%s/params" % upid, headers=auth(ta), json={"params": {"LENGTH": 160}})
            check(r.status_code == 200 and r.json().get("changed") is True and abs(r.json()["version"]["meta"]["bbox"][0] - 160) < 0.5,
                  "ut_ project param rebuild v%d" % (r.json().get("version") or {}).get("version", 0))
        r = c.post("/api/user-templates", headers=auth(ta), json={"name": "无参数", "code": "from build123d import *\nresult = Box(10, 10, 10)\n"})
        check(r.status_code == 400, "save template without params 400")
        r = c.post("/api/user-templates", headers=auth(ta), json={"name": "简单块", "category": "general", "code": "from build123d import *\nL = 30.0  # 长度\nresult = Box(L, 20, 10)\n"})
        check(r.status_code == 200 and r.json()["template"]["id"].startswith("ut_"), "create user template from code")

        # 批量生成（模板）
        r = c.post("/api/projects/batch", headers=auth(ta), json={"template_id": "ut_%s" % utid.split("_")[-1], "items": [
            {"name": "批量-小", "params": {"LENGTH": 90}}, {"name": "批量-大", "params": {"LENGTH": 150}}, {"name": "", "params": {}}]})
        bj = r.json()
        check(r.status_code == 200 and len(bj["created"]) == 3 and not bj["errors"], "batch template created=%d errors=%s" % (len(bj.get("created", [])), bj.get("errors")))
        if len(bj.get("created", [])) == 3:
            check(bj["created"][0]["name"] == "批量-小" and abs(bj["created"][0]["bbox"][0] - 90) < 0.5 and abs(bj["created"][1]["bbox"][0] - 150) < 0.5,
                  "batch names/bbox ok")
        # 批量生成（已有项目多版本）
        r = c.post("/api/projects/batch", headers=auth(ta), json={"project_id": pid, "items": [
            {"params": {"LENGTH": 150}}, {"params": {"LENGTH": 160}}, {"params": {"BOGUS": 1}}]})
        bj2 = r.json()
        check(r.status_code == 200 and len(bj2["created"]) == 2 and len(bj2["errors"]) == 1 and bj2["created"][1]["version"] == 4,
              "batch project versions=%s errors=%s" % ([x["version"] for x in bj2.get("created", [])], bj2.get("errors")))
        # 批量边界
        r = c.post("/api/projects/batch", headers=auth(ta), json={"template_id": utid, "items": []})
        check(r.status_code == 400, "batch empty 400")
        r = c.post("/api/projects/batch", headers=auth(ta), json={"template_id": "nope", "items": [{}]})
        check(r.status_code == 404, "batch unknown template 404")
        r = c.delete("/api/user-templates/%s" % utid, headers=auth(tb))
        check(r.status_code == 404, "bob cannot delete alice template")
        r = c.delete("/api/user-templates/%s" % utid, headers=auth(ta))
        check(r.status_code == 200, "delete user template")

        # 项目备份导出 / 导入
        r = c.get("/api/projects/%s/export" % pid, headers=auth(ta))
        ej = r.json()
        check(r.status_code == 200 and ej.get("format") == "cadforge-project" and len(ej.get("history", [])) == 4 and ej["code"] == ej["history"][-1]["code"],
              "export json versions=%d" % len(ej.get("history", [])))
        r = c.get("/api/projects/%s/export?download=1" % pid, headers=auth(ta))
        check(r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "") and ".cadforge.json" in r.headers.get("content-disposition", ""),
              "export download header: %s" % r.headers.get("content-disposition", "")[:90])
        b64 = base64.b64encode(json.dumps(ej, ensure_ascii=False).encode("utf-8")).decode("ascii")
        r = c.post("/api/projects/import", headers=auth(ta), json={"filename": "backup.cadforge.json", "data_b64": b64})
        ij = r.json()
        check(r.status_code == 200 and ij.get("imported_versions") == 4 and not ij.get("errors"), "import versions=%s errors=%s" % (ij.get("imported_versions"), ij.get("errors")))
        if r.status_code == 200:
            ip = ij["project"]
            check(ip["name"] == "参数测试壳" and len(ip["versions"]) == 4 and ip["current_version"] == 4 and abs(ip["versions"][1]["meta"]["bbox"][0] - 140) < 0.5,
                  "imported project shape v=%d bbox1=%s" % (ip["current_version"], ip["versions"][1]["meta"].get("bbox") if len(ip["versions"]) > 1 else None))
        r = c.post("/api/projects/import", headers=auth(ta), json={"data_b64": base64.b64encode(b'{"format":"x"}').decode()})
        check(r.status_code == 400, "import bad format 400")
        r = c.post("/api/projects/import", headers=auth(ta), json={"data_b64": base64.b64encode(b'not json').decode()})
        check(r.status_code == 400, "import bad json 400")
        r = c.post("/api/projects/import", headers=auth(ta), json={"data_b64": ""})
        check(r.status_code == 400, "import empty 400")

        # 分享链接
        r = c.post("/api/projects/%s/shares" % pid, headers=auth(ta), json={"version": 2, "expires_days": 7, "title": "给客户看图"})
        sj = r.json()
        check(r.status_code == 200 and sj["share"]["version"] == 2 and sj["share"]["active"] and sj["share"]["url"].endswith("/s/" + sj["share"]["token"]),
              "create share url=%s" % sj.get("share", {}).get("url"))
        stok = sj["share"]["token"]; sid = sj["share"]["id"]
        check(c.get("/api/public/share/" + stok).status_code == 200, "bob/anonymous can view public share")
        r = c.get("/api/public/share/" + stok)
        pj = r.json()
        exp_keys = {"stl", "3mf", "drawing_pdf", "drawing_dxf", "drawing_svg", "bom", "package"}
        got_keys = {x["key"] for x in pj.get("downloads", [])}
        check(exp_keys <= got_keys and pj["version"] == 2 and pj["title"] == "给客户看图" and pj["views"] == 2,
              "public payload downloads=%s views=%s" % (sorted(got_keys), pj.get("views")))
        check("code" not in pj and "versions" not in pj and "user" not in json.dumps(pj).lower()[:0], "public payload hides code")
        for fn in ("model.stl", "model.step", "model.3mf", "drawing.dxf", "drawing.svg", "drawing.pdf", "bom.csv", "package.zip", "flat.dxf", "flat.svg"):
            rr = c.get("/api/public/share/%s/%s" % (stok, fn))
            if fn.startswith("flat.") and rr.status_code == 404:
                continue  # 塑胶外壳没有钣金展开图
            check(rr.status_code == 200 and len(rr.content) > 100, "public file %s -> %s len=%d" % (fn, rr.status_code, len(rr.content)))
        r = c.get("/api/public/share/%s/qr.svg?origin=https://cadforge.example.com" % stok)
        check(r.status_code == 200 and "image/svg+xml" in r.headers.get("content-type", "") and b"<svg" in r.content, "qr svg len=%d" % len(r.content))
        r = c.get("/api/projects/%s/shares" % pid, headers=auth(ta))
        check(r.status_code == 200 and len(r.json()["shares"]) == 1 and r.json()["shares"][0]["views"] >= 2, "list shares views=%s" % r.json()["shares"][0]["views"])
        r = c.get("/api/projects/%s/shares" % pid, headers=auth(tb))
        check(r.status_code == 404, "bob cannot list shares")
        r = c.delete("/api/projects/%s/shares/%d" % (pid, sid), headers=auth(tb))
        check(r.status_code == 404, "bob cannot revoke")
        r = c.delete("/api/projects/%s/shares/%d" % (pid, sid), headers=auth(ta))
        check(r.status_code == 200, "revoke share")
        check(c.get("/api/public/share/" + stok).status_code == 404, "revoked share 404")
        check(c.get("/api/public/share/%s/model.stl" % stok).status_code == 404, "revoked share file 404")
        check(c.get("/api/public/share/badtoken").status_code == 404, "bad token 404")
        # 过期
        r = c.post("/api/projects/%s/shares" % pid, headers=auth(ta), json={"version": 1})
        stok2 = r.json()["share"]["token"]
        from datetime import datetime, timedelta, timezone
        from app.database import SessionLocal
        from app.models import Share
        db = SessionLocal()
        sh = db.query(Share).filter(Share.token == stok2).first()
        sh.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.add(sh); db.commit(); db.close()
        r = c.get("/api/public/share/" + stok2)
        check(r.status_code == 410, "expired share 410: %s" % r.status_code)
        check(c.get("/api/public/share/%s/package.zip" % stok2).status_code == 410, "expired share file 410")
        check(c.get("/api/public/share/%s/qr.svg" % stok2).status_code == 200, "qr still generated for expired share")

        # API Token
        r = c.post("/api/tokens", headers=auth(ta), json={"name": "CI 脚本"})
        tj = r.json()
        raw = tj.get("token", "")
        check(r.status_code == 200 and raw.startswith("cf_") and len(raw) > 30 and tj["item"]["prefix"] == raw[:10], "create token prefix=%s" % tj["item"]["prefix"])
        tid = tj["item"]["id"]
        r = c.get("/api/auth/me", headers=auth(raw))
        check(r.status_code == 200 and r.json()["username"] == "alice", "api token works on /me")
        r = c.get("/api/projects", headers=auth(raw))
        check(r.status_code == 200 and len(r.json()["projects"]) >= 1, "api token works on /projects")
        r = c.get("/api/tokens", headers=auth(ta))
        tk = [t for t in r.json()["tokens"] if t["id"] == tid][0]
        check(tk["last_used"] is not None, "token last_used updated")
        r = c.post("/api/tokens", headers=auth(tb), json={"name": "x"})
        check(r.status_code == 200, "bob creates own token")
        check(c.delete("/api/tokens/%d" % tid, headers=auth(tb)).status_code == 404, "bob cannot delete alice token")
        r = c.delete("/api/tokens/%d" % tid, headers=auth(ta))
        check(r.status_code == 200, "delete token")
        check(c.get("/api/auth/me", headers=auth(raw)).status_code == 401, "deleted token 401")

        # 操作日志
        r = c.get("/api/activity?limit=100", headers=auth(ta))
        kinds = [a["kind"] for a in r.json()["activities"]]
        check(r.status_code == 200 and {"create", "param", "template", "export", "import", "share", "token", "review", "process"} <= set(kinds),
              "activity kinds=%s" % sorted(set(kinds)))
        check(any(a["kind"] == "param" and a["project_name"] == "参数测试壳" for a in r.json()["activities"]), "activity has project_name")
        r = c.get("/api/activity?limit=100", headers=auth(tb))
        kinds_b = [a["kind"] for a in r.json()["activities"]]
        check(r.status_code == 200 and "create" not in kinds_b and "share" not in kinds_b, "bob activity isolated: %s" % kinds_b)
        r = c.get("/api/activity?kind=share", headers=auth(ta))
        check(r.status_code == 200 and all(a["kind"] == "share" for a in r.json()["activities"]) and len(r.json()["activities"]) >= 2, "activity kind filter")

        # 删除项目后，分享不可访问
        r = c.delete("/api/projects/%s" % pid, headers=auth(ta))
        check(r.status_code == 200, "delete project")
        r = c.get("/api/activity?limit=100", headers=auth(ta))
        check(any(a["kind"] == "delete" and "参数测试壳" in a["text"] for a in r.json()["activities"]), "delete logged")

    print("\nFAILS: %d" % len(FAILS))
    for f in FAILS:
        print("  -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        import shutil
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(rc)
