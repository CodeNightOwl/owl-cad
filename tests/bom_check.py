# -*- coding: utf-8 -*-
"""装配零件属性 + 自动 BOM 明细表 + CSV 导出检查。"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cadforge_bom_")
os.environ["CADFORGE_DATA_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok  - " if cond else "  FAIL- ") + msg)
    if not cond:
        FAILS.append(msg)


def auth(tok):
    return {"Authorization": "Bearer " + tok}


def main():
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        A = auth(r.json()["token"])
        r = c.post("/api/projects", headers=A, json={"name": "asm_bom", "category": "general"})
        check(r.status_code == 200, "create assembly project: %s" % r.text[:120])
        pid = r.json()["id"]
        r = c.post("/api/projects", headers=A, json={"name": "part_bom", "category": "general"})
        check(r.status_code == 200, "create part project: %s" % r.text[:120])
        p2 = r.json()["id"]
        ver = c.get("/api/projects/%s" % p2, headers=A).json()["current"]["version"]

        items = [
            {"id": "ia", "name": "底板", "project": p2, "version": ver, "x": 0, "part_no": "OWL-001", "material": "6061-T6", "supplier": "自制", "note": "阳极氧化"},
            {"id": "ib", "name": "底板", "project": p2, "version": ver, "x": 120, "part_no": "OWL-001", "material": "6061-T6", "supplier": "自制", "note": "阳极氧化"},
            {"id": "ic", "name": "垫块", "project": p2, "version": ver, "x": 240, "part_no": "OWL-002", "material": "PLA", "supplier": "外购", "note": ""},
            {"id": "id", "name": "隐藏件", "project": p2, "version": ver, "x": 360, "visible": False, "part_no": "OWL-003", "material": "ABS"},
        ]
        r = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": items, "mates": []})
        check(r.status_code == 200, "put assembly: %s" % r.text[:160])
        jr = r.json()
        it_a = next(x for x in jr["items"] if x["id"] == "ia")
        check(it_a.get("part_no") == "OWL-001" and it_a.get("material") == "6061-T6" and it_a.get("supplier") == "自制" and it_a.get("note") == "阳极氧化",
              "part attributes returned in payload")
        bom = jr.get("bom") or []
        check(len(bom) == 2, "bom has 2 lines (hidden excluded, duplicates merged): %s" % [(b["part_no"], b["qty"]) for b in bom])
        b1 = next((b for b in bom if b["part_no"] == "OWL-001"), {})
        check(b1.get("qty") == 2 and b1.get("total_mass_g") == round(b1.get("unit_mass_g", 0) * 2, 2) and b1.get("material") == "6061-T6",
              "bom line aggregated: qty=%s unit=%s total=%s" % (b1.get("qty"), b1.get("unit_mass_g"), b1.get("total_mass_g")))
        check(not any(b["part_no"] == "OWL-003" for b in bom), "hidden part excluded from BOM")
        check(b1.get("no") == 1 and all(b.get("no") == i + 1 for i, b in enumerate(bom)), "bom line numbering")

        # 持久化：GET 后属性和 BOM 仍在
        g = c.get("/api/projects/%s/assembly" % pid, headers=A).json()
        gi = next(x for x in g["items"] if x["id"] == "ib")
        check(gi.get("part_no") == "OWL-001" and gi.get("material") == "6061-T6", "part attributes persisted")
        check(len(g.get("bom") or []) == 2, "bom returned by GET /assembly")

        # 编辑属性后重新保存
        items2 = [dict(x) for x in items]
        items2[2]["part_no"] = "OWL-009"
        items2[2]["material"] = "钢"
        r2 = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": items2, "mates": []})
        bom2 = r2.json().get("bom") or []
        check(any(b["part_no"] == "OWL-009" and b["material"] == "钢" for b in bom2), "edited part attributes reflected in BOM")

        # CSV 导出
        r = c.get("/api/projects/%s/assembly/bom.csv" % pid, headers=A)
        txt = r.content.decode("utf-8-sig") if r.status_code == 200 else ""
        check(r.status_code == 200 and "text/csv" in r.headers.get("content-type", ""), "bom.csv status/content-type: %s" % r.status_code)
        check("OWL-001" in txt and "OWL-009" in txt and "6061-T6" in txt and "合计" in txt and "OWL-003" not in txt,
              "bom.csv content (BOM/headers/total, hidden excluded)")
        lines = [x for x in txt.splitlines() if x.strip()]
        check(len(lines) == 4, "bom.csv rows = header + 2 lines + total: %d" % len(lines))

        # 空装配 CSV 也能导出（仅表头 + 合计）
        r = c.post("/api/projects", headers=A, json={"name": "empty_asm", "category": "general"})
        pe = r.json()["id"]
        r = c.get("/api/projects/%s/assembly/bom.csv" % pe, headers=A)
        check(r.status_code == 200 and "图号" in r.content.decode("utf-8-sig"), "empty assembly bom.csv")

        # 未授权访问被拒绝
        r = c.get("/api/projects/%s/assembly/bom.csv" % pid)
        check(r.status_code == 401, "bom.csv requires auth")

    print("\n=== %s ===" % ("ALL PASSED" if not FAILS else "%d FAILED" % len(FAILS)))
    for f in FAILS:
        print("  -", f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
