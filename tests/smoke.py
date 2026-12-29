# -*- coding: utf-8 -*-
"""后端接口冒烟测试（不调用真实 LLM，使用临时数据目录）。"""
import os
import shutil
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="cadforge_smoke_")
os.environ["CADFORGE_DATA_DIR"] = TMP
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
        r = c.get("/api/health"); check(r.status_code == 200 and r.json()["ok"], "health %s" % r.json())
        r = c.get("/api/categories"); cats = [x["key"] for x in r.json()["categories"]]
        check(cats == ["plastic_enclosure", "sheet_metal", "mechanical", "bracket", "general"], "categories")

        # auth：默认账号 admin / admin123 启动时自动创建
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        check(r.status_code == 200 and r.json()["user"]["username"] == "admin" and r.json()["user"]["is_admin"] is True,
              "default account admin/admin123 login (admin)")
        r = c.get("/api/auth/me", headers=auth(r.json()["token"])); check(r.status_code == 200, "default account me")
        r = c.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        check(r.status_code == 401, "default account wrong password 401")

        r = c.post("/api/auth/register", json={"username": "alice", "password": "secret123", "display_name": "Alice"})
        check(r.status_code == 200 and r.json()["user"]["is_admin"] is False, "register alice (not admin, default admin exists)")
        ta = r.json()["token"]
        r = c.post("/api/auth/register", json={"username": "alice", "password": "secret123"})
        check(r.status_code == 409, "duplicate register 409")
        r = c.post("/api/auth/register", json={"username": "bob", "password": "secret456"})
        check(r.status_code == 200 and r.json()["user"]["is_admin"] is False, "register bob")
        tb = r.json()["token"]
        r = c.post("/api/auth/register", json={"username": "x", "password": "secret456"})
        check(r.status_code == 422 or r.status_code == 400, "short username rejected: %s" % r.status_code)
        r = c.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
        check(r.status_code == 401, "wrong password 401")
        r = c.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
        check(r.status_code == 200, "login alice")
        ta = r.json()["token"]
        r = c.get("/api/auth/me", headers=auth(ta)); check(r.json()["username"] == "alice", "me")
        r = c.get("/api/auth/me"); check(r.status_code == 401, "me without token 401")
        r = c.get("/api/auth/me", headers=auth("bad.token.xx")); check(r.status_code == 401, "me bad token 401")

        # templates
        r = c.get("/api/templates", headers=auth(ta)); tj = r.json()
        check(len(tj["templates"]) == 40 and len(tj["groups"]) == 5, "templates 40 / 5 groups: %d/%d" % (len(tj["templates"]), len(tj["groups"])))
        r = c.get("/api/templates/br_plate", headers=auth(ta))
        check(r.status_code == 200 and "def " in r.json().get("code", "") or "from build123d" in r.json().get("code", ""), "template detail br_plate")
        r = c.post("/api/templates/mech_gear/build", headers=auth(ta), json={"params": {"module": 2, "teeth": 20}})
        check(r.status_code == 200 and "GEAR" in r.json()["code"].upper() or r.status_code == 200, "template build mech_gear")
        r = c.get("/api/templates/nope", headers=auth(ta)); check(r.status_code == 404, "template 404")

        # create projects for every category
        projs = {}
        for key in cats:
            r = c.post("/api/projects", headers=auth(ta), json={"name": "", "category": key})
            ok = r.status_code == 200
            if not ok:
                print("      create error:", r.status_code, r.text[:300])
            check(ok and r.json()["current_version"] == 1, "create project %s" % key)
            if ok:
                projs[key] = r.json()
        pj = projs["plastic_enclosure"]
        pid = pj["id"]
        m0 = pj["current"]["meta"]
        check(m0.get("valid") is not False and m0.get("watertight") is not False and m0.get("solids") == 1, "plastic meta valid/watertight sol=%s" % m0.get("solids"))
        check(len(pj["versions"]) == 1 and len(pj["messages"]) == 1, "plastic v1 + 1 message")
        check(pj["category_info"]["supports_concept"] is True, "category_info concept")

        # files
        r = c.get(pj["current"]["stl_url"], headers=auth(ta)); check(r.status_code == 200 and len(r.content) > 1000, "plastic stl")
        r = c.get(pj["current"]["step_url"], headers=auth(ta)); check(r.status_code == 200 and len(r.content) > 1000, "plastic step")
        r = c.get(pj["current"]["drawing_url"], headers=auth(ta))
        check(r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and b"<svg" in r.content, "plastic drawing.svg (%d bytes)" % len(r.content))
        r = c.get("/api/projects/%s/versions/1/drawing.svg?download=1" % pid, headers=auth(ta))
        check(r.status_code == 200 and "attachment" in r.headers.get("content-disposition", ""), "drawing download header")
        check(bool(pj["current"].get("drawing_dxf_url")), "plastic drawing_dxf_url present")
        r = c.get(pj["current"]["drawing_dxf_url"], headers=auth(ta))
        check(r.status_code == 200 and r.headers["content-type"].startswith("application/dxf")
              and b"SECTION" in r.content and b"DIMENSION" in r.content and b"AC1024" in r.content,
              "plastic drawing.dxf (%d bytes)" % len(r.content))
        r = c.get("/api/projects/%s/versions/1/drawing.dxf?download=1" % pid, headers=auth(ta))
        check(r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "") and ".dxf" in r.headers.get("content-disposition", ""), "drawing.dxf download header")
        r = c.get("/api/projects/%s/versions/1/drawing.dxf" % pid, headers=auth(tb)); check(r.status_code == 404, "bob cannot read alice drawing.dxf")
        r = c.get("/api/projects/%s/versions/1/drawing.json" % pid, headers=auth(ta)); check(r.status_code == 200 and "front" in r.json(), "drawing.json")
        r = c.get("/api/projects/%s/versions/1/flat.dxf" % pid, headers=auth(ta)); check(r.status_code == 404, "plastic has no dxf 404")

        ps = projs["sheet_metal"]
        check(ps["current"]["files"]["dxf"] and ps["current"]["files"]["flat_svg"] and ps["current"]["files"]["drawing"], "sheet files flags")
        r = c.get(ps["current"]["dxf_url"], headers=auth(ta)); check(r.status_code == 200 and len(r.content) > 500, "sheet dxf")
        r = c.get(ps["current"]["flat_svg_url"], headers=auth(ta)); check(r.status_code == 200 and b"<svg" in r.content, "sheet flat.svg")
        r = c.get(ps["current"]["drawing_url"], headers=auth(ta)); check(r.status_code == 200 and b"<svg" in r.content, "sheet drawing.svg")
        r = c.get("/api/projects/%s/versions/1/model.stl?download=1" % ps["id"], headers=auth(ta))
        check(r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "") and ".stl" in r.headers.get("content-disposition", ""), "stl download header")

        # isolation
        r = c.get("/api/projects/%s" % pid, headers=auth(tb)); check(r.status_code == 404, "bob cannot read alice project")
        r = c.get("/api/projects/%s/versions/1/model.stl" % pid, headers=auth(tb)); check(r.status_code == 404, "bob cannot read alice stl")
        r = c.post("/api/projects/%s/restore" % pid, headers=auth(tb), json={"version": 1}); check(r.status_code == 404, "bob cannot restore alice")
        r = c.delete("/api/projects/%s" % pid, headers=auth(tb)); check(r.status_code == 404, "bob cannot delete alice")
        r = c.get("/api/projects", headers=auth(tb)); check(r.json()["projects"] == [], "bob list empty")
        r = c.get("/api/projects", headers=auth(ta)); check(len(r.json()["projects"]) == 5, "alice list 5")
        r = c.get("/api/projects/%s" % pid); check(r.status_code == 401, "project without token 401")

        # from-template (all templates? subset: br_plate + sm_box)
        for tid in ("br_plate", "sm_box"):
            r = c.post("/api/projects/from-template", headers=auth(ta), json={"template_id": tid, "params": {}})
            ok = r.status_code == 200
            if not ok:
                print("      from-template error:", r.status_code, r.text[:300])
            check(ok and r.json()["template_id"] == tid, "from-template %s" % tid)
            if ok and tid == "sm_box":
                psm = r.json()
                check(psm["current"]["files"]["dxf"] and psm["current"]["files"]["drawing"], "sm_box flat+drawing")
                r2 = c.get(psm["current"]["drawing_url"], headers=auth(ta)); check(r2.status_code == 200 and b"<svg" in r2.content, "sm_box drawing.svg")
        r = c.post("/api/projects/from-template", headers=auth(ta), json={"template_id": "nope"})
        check(r.status_code == 404, "from-template 404")

        # manual run
        code = pj["code"].replace("LENGTH = 120.0", "LENGTH = 140.0")
        r = c.post("/api/projects/%s/run" % pid, headers=auth(ta), json={"code": code, "note": "加长到 140"})
        ok = r.status_code == 200
        if not ok:
            print("      run error:", r.status_code, r.text[:300])
        check(ok and r.json()["version"]["version"] == 2, "manual run → v2")
        r = c.post("/api/projects/%s/run" % pid, headers=auth(ta), json={"code": "raise RuntimeError('boom')"})
        check(r.status_code == 400 and "boom" in r.json()["detail"], "bad manual run 400: %s" % r.json().get("detail"))
        r = c.get("/api/projects/%s" % pid, headers=auth(ta)); pj = r.json()
        check(pj["current_version"] == 2 and len(pj["versions"]) == 2, "still v2 after failed run")
        check(abs(pj["current"]["meta"]["bbox"][0] - 140.0) < 0.05, "v2 bbox L≈140: %s" % pj["current"]["meta"]["bbox"])
        r = c.post("/api/projects/%s/restore" % pid, headers=auth(ta), json={"version": 1})
        check(r.status_code == 200 and r.json()["changed"] is True, "restore v1")
        r = c.get("/api/projects/%s" % pid, headers=auth(ta)); pj = r.json()
        check(pj["current_version"] == 1 and abs(pj["current"]["meta"]["bbox"][0] - 120.0) < 0.05, "current back to v1 bbox 120")
        check(pj["messages"][-1]["content"].startswith("已恢复到版本 v1"), "restore message")
        r = c.post("/api/projects/%s/restore" % pid, headers=auth(ta), json={"version": 99}); check(r.status_code == 404, "restore missing 404")

        # patch & rename
        r = c.patch("/api/projects/%s" % pid, headers=auth(ta), json={"name": "温控器外壳", "description": "壁挂"})
        check(r.status_code == 200 and r.json()["name"] == "温控器外壳" and r.json()["description"] == "壁挂", "patch project")
        r = c.get("/api/projects/%s/versions/1/model.stl?download=1" % pid, headers=auth(ta))
        cd = r.headers.get("content-disposition", "")
        check("attachment" in cd and "%E6%B8%A9" in cd, "chinese download filename encoded: %s" % cd[:80])

        # chat with fake LLM (monkeypatch)
        import app.routers.generate as gmod
        import app.generation as genmod

        orig_model = gmod.generate_model
        orig_concept = gmod.generate_concept
        orig_final = gmod.generate_final_model

        def fake_model(message, current_code, **kw):
            if "reset" in message:
                return {"kind": "reset", "reply": "已恢复默认示例。"}
            if "noop" in message:
                return {"kind": "nochange", "reply": "没有可改的。"}
            return {"kind": "ok", "code": code, "meta": {"bbox": [140, 80, 45], "valid": True, "watertight": True, "volume": 1.0}, "reply": "已加长到 140mm"}

        gmod.generate_model = fake_model
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "加长到 140"})
        ok = r.status_code == 200
        if not ok:
            print("      chat error:", r.status_code, r.text[:300])
        j = r.json() if ok else {}
        check(ok and j["kind"] == "ok" and j["changed"] and j["version"]["version"] == 3, "chat ok → v3")
        check(j["user_message"]["content"] == "加长到 140" and j["assistant_message"]["kind"] == "model", "chat messages")
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "重置 reset"})
        j = r.json(); check(j["kind"] == "reset" and j["changed"] and j["version"]["version"] == 4, "chat reset → v4")
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "再来一次 reset"})
        j = r.json(); check(j["kind"] == "nochange" and not j["changed"] and "已经是默认" in j["reply"], "chat reset again nochange")
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "noop"})
        j = r.json(); check(j["kind"] == "nochange" and not j["changed"], "chat nochange")

        # concept flow with fake
        def fake_concept(message, category=None, prev=None, out_dir=None):
            code = "from build123d import *\nresult = Box(50, 40, 30)\n"
            meta, err = genmod.run_to_dir(code, out_dir)
            return {"kind": "ok", "code": code, "spec": {"product": "测试盒", "overall": {"length": 50, "width": 40, "height": 30}}, "meta": meta, "reply": "外观方案 A"}

        def fake_final(spec, concept_code, prev_model_code=None, category=None, out_dir=None):
            c2 = "from build123d import *\nresult = Box(50, 40, 30)\n"
            meta, err = genmod.run_to_dir(c2, out_dir)
            return {"kind": "ok", "code": c2, "meta": meta, "reply": "结构模型完成"}

        gmod.generate_concept = fake_concept
        gmod.generate_final_model = fake_final
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "出外观方案", "mode": "concept"})
        ok = r.status_code == 200
        if not ok:
            print("      concept error:", r.status_code, r.text[:400])
        j = r.json() if ok else {}
        check(ok and j["kind"] == "ok" and j["concept"] and j["concept"]["status"] == "pending" and j["concept"]["stl_url"], "concept pending created")
        cid = j["concept"]["id"]
        r = c.get(j["concept"]["stl_url"], headers=auth(ta)); check(r.status_code == 200 and len(r.content) > 500, "concept stl")
        r = c.get("/api/projects/%s" % pid, headers=auth(ta)); pj = r.json()
        check(pj["concepts"][-1]["status"] == "pending" and pj["concepts"][-1]["base_version"] == 4, "concept in detail base_version 4")
        r = c.post("/api/projects/%s/concepts/%d/confirm" % (pid, cid), headers=auth(tb)); check(r.status_code == 404, "bob cannot confirm")
        r = c.post("/api/projects/%s/concepts/%d/confirm" % (pid, cid), headers=auth(ta))
        ok = r.status_code == 200
        if not ok:
            print("      confirm error:", r.status_code, r.text[:400])
        j = r.json() if ok else {}
        check(ok and j["kind"] == "ok" and j["changed"] and j["version"]["version"] == 5 and j["concept"]["status"] == "confirmed" and j["concept"]["version"] == 5, "confirm → v5")
        r = c.post("/api/projects/%s/concepts/%d/confirm" % (pid, cid), headers=auth(ta)); check(r.status_code == 400, "confirm twice 400")
        r = c.get("/api/projects/%s" % pid, headers=auth(ta)); pj = r.json()
        check(pj["spec"].get("product") == "测试盒" and pj["versions"][-1]["source"] == "concept" and pj["versions"][-1]["concept_id"] == cid, "project spec + version source concept: spec=%s src=%s cid=%s/%s" % (pj["spec"].get("product"), pj["versions"][-1]["source"], pj["versions"][-1]["concept_id"], cid))
        check(pj["current"]["files"]["drawing"] is True, "concept version has drawing.json")
        r = c.get(pj["current"]["drawing_url"], headers=auth(ta)); check(r.status_code == 200 and b"<svg" in r.content, "drawing.svg with spec")
        r = c.get("/api/projects/%s/concepts/%d/model.stl" % (pid, cid), headers=auth(tb)); check(r.status_code == 404, "bob cannot read concept stl")

        # concept on unsupported category
        pm = projs["mechanical"]["id"]
        r = c.post("/api/projects/%s/chat" % pm, headers=auth(ta), json={"message": "出外观方案", "mode": "concept"})
        check(r.status_code == 200 and r.json()["kind"] == "nochange" and "不支持" in r.json()["reply"], "mechanical concept unsupported")

        # concept error path
        def bad_concept(message, category=None, prev=None, out_dir=None):
            return {"kind": "error", "reply": "外观方案生成失败：xx", "error": "xx"}
        gmod.generate_concept = bad_concept
        r = c.post("/api/projects/%s/chat" % pid, headers=auth(ta), json={"message": "再来", "mode": "concept"})
        jj = r.json()
        check(r.status_code == 200 and jj["kind"] == "error" and jj["concept"] is None, "concept error path: %s %s" % (r.status_code, str(jj)[:200]))
        gmod.generate_model = orig_model
        gmod.generate_concept = orig_concept
        gmod.generate_final_model = orig_final

        # change password
        r = c.post("/api/auth/change-password", headers=auth(tb), json={"old_password": "bad", "new_password": "newpass1"}); check(r.status_code == 400, "change pw wrong old 400")
        r = c.post("/api/auth/change-password", headers=auth(tb), json={"old_password": "secret456", "new_password": "newpass1"}); check(r.status_code == 200, "change pw ok")
        r = c.post("/api/auth/login", json={"username": "bob", "password": "newpass1"}); check(r.status_code == 200, "login new pw")

        # delete
        r = c.delete("/api/projects/%s" % pid, headers=auth(ta)); check(r.status_code == 200, "delete project")
        pdir = os.path.join(TMP, "files", pid)
        check(not os.path.exists(pdir), "project files removed")
        r = c.get("/api/projects/%s" % pid, headers=auth(ta)); check(r.status_code == 404, "deleted project 404")

    print("\nFAILS:", len(FAILS))
    for f in FAILS:
        print("  -", f)
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
