# -*- coding: utf-8 -*-
"""把同目录下的多个零件脚本包成函数，生成“整机装配”脚本 00_assembly.py（Compound 多实体）。"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

KITS = {
    "remote": {
        "title": "手持遥控器 · 整机装配（后壳 + 前盖 + 按键 + 电池盖）",
        "parts": [("back_shell", "01_back_shell.py"), ("front_shell", "02_front_shell.py"),
                  ("keypad", "03_keypad.py"), ("battery_door", "04_battery_door.py")],
    },
    "camera": {
        "title": "室内枪式摄像头 · 整机装配（机身 + 前盖 + 遮阳罩 + 壁装支架）",
        "parts": [("body", "02_body.py"), ("front_cover", "01_front_cover.py"),
                  ("sunshield", "03_sunshield.py"), ("bracket", "04_bracket.py")],
    },
}


def main():
    for kit, cfg in KITS.items():
        out = ["from build123d import *", "from cadlib import *", "import math", "",
               '"""%s' % cfg["title"],
               "由各零件脚本自动合并（examples/make_assembly.py 生成），所有零件共用同一装配坐标系。",
               "result 为 Compound：一次看到整机装配效果；把下方参数 PART_GAP 调大（例如 25~60）即可沿 X 展开成爆炸图。", '"""', "",
               "PART_GAP = 0.0     # 爆炸间距 (mm)", ""]
        for fn, fname in cfg["parts"]:
            with open(os.path.join(HERE, kit, fname), "r", encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            body = [ln for ln in lines if not re.match(r"^(from build123d import \*|from cadlib import \*|import math)\s*$", ln)]
            out.append("")
            out.append("def make_%s():" % fn)
            out.append('    """%s"""' % fname)
            for ln in body:
                s = re.sub(r"^result\s*=\s*part\s*$", "return part", ln)
                out.append(("    " + s) if s.strip() else "")
            out.append("")
        out.append("_parts = [%s]" % ", ".join("make_%s()" % fn for fn, _ in cfg["parts"]))
        out.append("result = Compound(children=[t.translate((PART_GAP * i, 0, 0)) for i, t in enumerate(_parts)])")
        out.append("")
        path = os.path.join(HERE, kit, "00_assembly.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out))
        print("wrote", path, len(out), "lines")


if __name__ == "__main__":
    main()
