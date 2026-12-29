# -*- coding: utf-8 -*-
"""部署后远端自检：使用临时数据目录，验证注册 / 模板生成 / 文件下载全链路（不污染线上数据）。"""
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cadforge_check_")
os.environ["CADFORGE_DATA_DIR"] = TMP
sys.path.insert(0, os.getcwd())  # 远端由后端目录执行（脚本本体在 /tmp）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def main():
    try:
        with TestClient(app) as c:
            r = c.get("/api/health")
            h = r.json() if r.status_code == 200 else {}
            check(r.status_code == 200 and h.get("ok"), "health %s" % h)
            check(bool(h.get("ai_configured")), "AI 配置已加载（ai_configured=%s）" % h.get("ai_configured"))

            r = c.post("/api/auth/register", json={"username": "chk_a", "password": "check1234"})
            check(r.status_code == 200 and r.json().get("token"), "注册用户 A")
            ta = {"Authorization": "Bearer " + r.json()["token"]}

            r = c.get("/api/templates", headers=ta)
            tpls = r.json().get("templates", []) if r.status_code == 200 else []
            check(r.status_code == 200 and len(tpls) >= 20, "模板数量 %d" % len(tpls))
            r = c.post("/api/auth/register", json={"username": "chk_b", "password": "check1234"})
            check(r.status_code == 200, "注册用户 B")
            tb = {"Authorization": "Bearer " + r.json()["token"]}

            for tid in ("sm_box", "br_plate"):
                r = c.post("/api/projects/from-template", headers=ta, json={"template_id": tid, "params": {}})
                ok = r.status_code == 200
                check(ok, "模板生成 %s (%s)" % (tid, r.status_code))
                if not ok:
                    print("      ", r.text[:300])
                    continue
                p = r.json()
                cur = p.get("current") or {}
                files = cur.get("files") or {}
                check(bool(files.get("stl")) and bool(files.get("step")), "%s 包含 STL+STEP" % tid)
                rs = c.get(cur.get("stl_url") or "", headers=ta)
                check(rs.status_code == 200 and len(rs.content) > 1000, "%s STL 下载 %d 字节" % (tid, len(rs.content)))
                rp = c.get(cur.get("step_url") or "", headers=ta)
                check(rp.status_code == 200 and b"ISO-10303-21" in rp.content[:200], "%s STEP 下载 %d 字节" % (tid, len(rp.content)))
                if tid == "sm_box":
                    check(bool(files.get("dxf")) and bool(files.get("drawing")), "sm_box 含展开图 DXF + 2D 工程图")
                    rd = c.get(cur.get("drawing_url") or "", headers=ta)
                    check(rd.status_code == 200 and b"<svg" in rd.content, "工程图 SVG %d 字节" % len(rd.content))
                    check(bool(cur.get("drawing_dxf_url")), "工程图 DXF 链接存在")
                    rx = c.get(cur.get("drawing_dxf_url") or "", headers=ta)
                    check(rx.status_code == 200 and b"DIMENSION" in rx.content and b"AC1024" in rx.content, "工程图 DXF %d 字节" % len(rx.content))
                    rf = c.get(cur.get("flat_svg_url") or "", headers=ta)
                    check(rf.status_code == 200 and b"<svg" in rf.content, "展开图 SVG %d 字节" % len(rf.content))
                rb = c.get(cur.get("stl_url") or "", headers=tb)
                check(rb.status_code == 404, "用户 B 不能读取用户 A 的模型")
                rl = c.get("/api/projects", headers=tb)
                check(rl.status_code == 200 and rl.json().get("projects") == [], "用户 B 项目列表为空")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("CHECK_RESULT: %s (fails=%d)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
