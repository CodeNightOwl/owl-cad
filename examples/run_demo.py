# -*- coding: utf-8 -*-
"""本地测试演示脚本：用与线上一模一样的沙箱 runner 跑每个零件，输出 STL/STEP/图纸到 examples/_out/<name>/。"""
import os
import sys
import time
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.normpath(os.path.join(HERE, "..", "backend"))
sys.path.insert(0, BACKEND)

from app.runner import run_code  # noqa: E402

OUT = os.path.join(HERE, "_out")


def main():
    pats = sys.argv[1:] or ["remote/*.py", "camera/*.py"]
    files = []
    for p in pats:
        files.extend(sorted(glob.glob(os.path.join(HERE, p))))
    fails = 0
    for f in files:
        rel = os.path.relpath(f, HERE).replace("\\", "/")
        name = os.path.splitext(os.path.basename(f))[0]
        outdir = os.path.join(OUT, name)
        os.makedirs(outdir, exist_ok=True)
        with open(f, "r", encoding="utf-8") as fh:
            code = fh.read()
        t0 = time.time()
        meta, err = run_code(
            code,
            stl_path=os.path.join(outdir, "model.stl"),
            step_path=os.path.join(outdir, "model.step"),
            dxf_path=os.path.join(outdir, "flat.dxf"),
            flat_svg_path=os.path.join(outdir, "flat.svg"),
            drawing_path=os.path.join(outdir, "drawing.json"),
        )
        dt = time.time() - t0
        if err:
            fails += 1
            print("[FAIL] %-28s %.1fs  %s" % (rel, dt, err[:600]))
        else:
            bb = meta.get("bbox")
            print("[ OK ] %-28s %.1fs  vol=%.1f cm3  bbox=%s  solids=%s valid=%s watertight=%s  cyl=%s arcs=%s flat=%s draw=%s" % (
                rel, dt, meta.get("volume", 0) / 1000.0,
                [round(x, 1) for x in bb] if bb else None,
                meta.get("solids"), meta.get("valid"), meta.get("watertight"),
                meta.get("cyl"), meta.get("arcs"), meta.get("flat"), meta.get("drawing")))
    print("FAILS:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
