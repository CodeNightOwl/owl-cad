# -*- coding: utf-8 -*-
"""自主 CAD Agent：围绕一个工程目标循环「生成脚本 → 运行校验 → 评估指标 → 自我修正」，直到收敛或达到轮数上限。"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np

from . import dfm_mold, llm, mesh_adv, prompts
from .generation import clean_outputs, run_to_dir, short_error

AGENT_SUFFIX = """

【Agent 模式】
你现在处于自主设计循环中：每轮只输出一个 JSON 对象，不要输出任何其他文字：
{"action": "edit" | "analyze" | "finish", "reply": "简短说明（中文，≤200 字）", "code": "完整 build123d 脚本（action=edit 时必填）"}
- action="edit"：给出完整的修改后脚本（必须从 from build123d import * 开始，最终实体赋给 result）。系统会运行脚本并校验几何（封闭性、体积、壁厚、DFM 分数等），把结果反馈给你。
- action="analyze"：不改代码，仅请求系统返回当前模型的分析指标（尺寸、封闭性、DFM 分数、问题提示），下一轮再决定如何修改。
- action="finish"：认为当前模型已满足目标，结束循环。
要求：每轮尽量针对反馈中的具体问题做小步、可验证的修改；脚本执行时间 < 30 秒；关键尺寸用常量并在 reply 中说明。
"""


def _brief(meta: dict) -> dict:
    bb = meta.get("bbox") or [0, 0, 0]
    vol = float(meta.get("volume") or 0)
    area = float(meta.get("area") or 0)
    holes = sum(1 for c in (meta.get("cyl") or []) if isinstance(c, dict) and c.get("kind") == "hole")
    mass = float(meta.get("mass_g") or 0)
    return {"bbox": [round(float(x), 2) for x in bb[:3]], "volume_cm3": round(vol / 1000.0, 3),
            "area_cm2": round(area / 100.0, 2), "mass_g": round(mass, 2), "holes": holes,
            "solids": int(meta.get("solids") or 1)}


def evaluate_dir(out_dir, meta: dict | None = None) -> dict:
    """对已生成的输出目录做几何 + DFM 评估，返回精简指标。"""
    out = {"ok": True, "metrics": {}}
    d = Path(out_dir)
    m: dict = {}
    try:
        mpath = d / "meta.json"
        if meta is None and mpath.is_file():
            meta = json.loads(mpath.read_text(encoding="utf-8"))
        if meta:
            m.update(_brief(meta))
    except Exception:  # noqa: BLE001
        pass
    stl = d / "model.stl"
    if stl.is_file():
        try:
            tris = mesh_adv.read_stl_bytes(stl.read_bytes())
            ana = mesh_adv.analyze(tris)
            m["watertight"] = ana.get("watertight")
            m["triangles"] = ana.get("triangles")
            m["shells"] = ana.get("shells")
            m["issues"] = ana.get("issues") or []
            if len(tris) <= 40000:
                try:
                    dfm = dfm_mold.analyze(tris, meta or {})
                    if dfm.get("ok"):
                        m["dfm_score"] = dfm.get("score")
                        m["dfm_tips"] = (dfm.get("tips") or [])[:4]
                        m["undercut_ratio"] = (dfm.get("best") or {}).get("undercut_ratio")
                except Exception:  # noqa: BLE001
                    pass
        except Exception as e:  # noqa: BLE001
            m["issues"] = ["网格读取失败：%s" % str(e)[:80]]
    out["metrics"] = m
    return out


def run_agent(p, goal: str, max_rounds: int = 3, out_root: str | None = None, max_tokens: int = 8000,
              category: str | None = None) -> dict:
    """运行自主设计循环。p 需具备 .category / .code / .name 属性。返回 {ok, code, meta, rounds, stopped, dir}。"""
    goal = (goal or "").strip()
    if not goal:
        raise ValueError("目标不能为空")
    max_rounds = max(1, min(5, int(max_rounds or 3)))
    cat = category or getattr(p, "category", "general") or "general"
    if out_root:
        root = Path(out_root)
        root.mkdir(parents=True, exist_ok=True)
        own_root = False
    else:
        root = Path(tempfile.mkdtemp(prefix="owl_agent_"))
        own_root = True

    system = prompts.build_system_prompt(cat) + AGENT_SUFFIX
    cur_code = getattr(p, "code", "") or ""
    user = ("【工程目标】%s\n\n【当前脚本（起点，可在此基础上修改，也可完全重写）】\n```python\n%s\n```\n\n"
            "请开始第 1 轮：输出 JSON（action/reply/code）。" % (goal, cur_code))
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]

    rounds: list[dict] = []
    best_code = None
    best_meta = None
    best_dir = None
    stopped = "max_rounds"
    last_err = ""
    for it in range(1, max_rounds + 1):
        t0 = time.time()
        try:
            data = llm.llm_call(messages, max_tokens=max_tokens)
        except Exception as e:  # noqa: BLE001
            last_err = str(e)[:300]
            rounds.append({"iter": it, "action": "error", "ok": False, "reply": "", "error": last_err})
            stopped = "ai_error"
            break
        action = str(data.get("action") or "").strip().lower()
        reply = str(data.get("reply") or "").strip()[:800]
        code = llm._strip_fence(data.get("code") or "") if isinstance(data.get("code"), str) else ""
        if action not in ("edit", "analyze", "finish"):
            action = "edit" if code else "finish"
        rec = {"iter": it, "action": action, "reply": reply, "ok": True, "duration_s": 0.0, "metrics": {}}
        if action == "finish":
            rounds.append(rec)
            stopped = "finish"
            if best_code is None and cur_code.strip():
                # 未做任何修改即结束：以当前版本脚本为结果
                try:
                    from .service import load_json, version_dir
                    d = version_dir(p.id, p.current_version or 1)
                    if (d / "model.stl").is_file():
                        best_code, best_dir = cur_code, d
                        best_meta = load_json((d / "meta.json").read_text(encoding="utf-8"), {}) if (d / "meta.json").is_file() else {}
                except Exception:  # noqa: BLE001
                    pass
            break
        if action == "analyze":
            if best_dir is not None:
                ev = evaluate_dir(best_dir, best_meta)
                rec["metrics"] = ev["metrics"]
            else:
                # 当前版本模型
                try:
                    from .service import version_dir
                    d = version_dir(p.id, p.current_version or 1)
                    if (d / "model.stl").is_file():
                        rec["metrics"] = evaluate_dir(d)["metrics"]
                except Exception:  # noqa: BLE001
                    pass
            rounds.append(rec)
            messages.append({"role": "assistant", "content": json.dumps({"action": "analyze", "reply": reply}, ensure_ascii=False)})
            fb = "【系统分析结果】\n" + json.dumps(rec["metrics"], ensure_ascii=False)
            fb += ("\n当前最佳脚本：\n```python\n%s\n```\n" % (best_code or cur_code)) if (best_code or cur_code) else ""
            rem = max_rounds - it
            fb += "请基于以上分析输出下一轮 JSON：如需修改则 action=\"edit\" 并给出完整脚本；已满足目标则 action=\"finish\"。剩余轮数：%d。" % rem
            messages.append({"role": "user", "content": fb})
            continue
        # action == "edit"
        if not code.strip():
            rec["ok"] = False
            rec["error"] = "未提供脚本代码"
            rec["duration_s"] = round(time.time() - t0, 2)
            rounds.append(rec)
            messages.append({"role": "assistant", "content": json.dumps({"action": "edit", "reply": reply}, ensure_ascii=False)})
            messages.append({"role": "user", "content": "上一轮 action=edit 但没有给出 code。请输出完整脚本，或 action=finish。"})
            continue
        out = root / ("r%d" % it)
        if out.exists():
            shutil.rmtree(out, ignore_errors=True)
        try:
            meta, err = run_to_dir(code, out)
        except Exception as e:  # noqa: BLE001
            meta, err = None, str(e)
        if err or not meta:
            clean_outputs(out)
            shutil.rmtree(out, ignore_errors=True)
            rec["ok"] = False
            rec["error"] = short_error(err or "运行失败")
            rec["duration_s"] = round(time.time() - t0, 2)
            rounds.append(rec)
            last_err = rec["error"]
            messages.append({"role": "assistant", "content": "```python\n%s\n```" % code[:12000]})
            messages.append({"role": "user", "content": "【系统反馈】第 %d 轮脚本运行失败：%s\n请修正脚本，输出下一轮 JSON（action=\"edit\" 并给出完整脚本，或 action=\"finish\"）。剩余轮数：%d。"
                             % (it, rec["error"], max_rounds - it)})
            continue
        (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        ev = evaluate_dir(out, meta)
        rec["metrics"] = ev["metrics"]
        rec["duration_s"] = round(time.time() - t0, 2)
        rounds.append(rec)
        if best_dir is not None and best_dir != out:
            shutil.rmtree(best_dir, ignore_errors=True)
        best_code, best_meta, best_dir = code, meta, out
        last_err = ""
        if it >= max_rounds:
            break
        messages.append({"role": "assistant", "content": "```python\n%s\n```" % code[:12000]})
        fb = ("【系统反馈】第 %d 轮脚本运行成功。模型指标：\n%s\n" % (it, json.dumps(ev["metrics"], ensure_ascii=False)))
        issues = ev["metrics"].get("issues") or []
        if issues:
            fb += "发现的问题：%s\n" % "；".join(issues[:5])
        tips = ev["metrics"].get("dfm_tips") or []
        if tips:
            fb += "DFM 提示：%s\n" % "；".join(tips[:4])
        fb += ("请判断是否已满足工程目标：满足则 action=\"finish\"；否则 action=\"edit\" 给出改进后的完整脚本（针对上述问题做小步修改）。剩余轮数：%d。" % (max_rounds - it))
        messages.append({"role": "user", "content": fb})

    ok = best_code is not None
    if not ok:
        if not last_err:
            last_err = "Agent 未产出可运行的模型"
        if own_root:
            shutil.rmtree(root, ignore_errors=True)
        return {"ok": False, "error": last_err, "code": "", "meta": None, "rounds": rounds, "stopped": stopped, "dir": None}
    return {"ok": True, "code": best_code, "meta": best_meta, "rounds": rounds, "stopped": stopped,
            "dir": str(best_dir), "error": "", "duration_s": round(sum(r.get("duration_s") or 0 for r in rounds), 2)}
