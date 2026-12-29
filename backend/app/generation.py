# -*- coding: utf-8 -*-
"""AI 生成流程：对话改模型、外观概念方案、确认后生成最终结构模型（均带一次自动修正）。"""
import json
import logging
import os
from pathlib import Path

from . import config
from .categories import DEFAULT_CATEGORY
from .llm import llm_call, llm_write_code, llm_write_concept, parse_code_action
from .prompts import CATEGORY_PROMPTS, FINALIZE_SUFFIX, build_system_prompt
from .runner import run_code

log = logging.getLogger("cadforge.gen")

OUT_FILES = ("model.stl", "model.step", "flat.dxf", "flat.svg", "drawing.json", "pick.bin")


def output_paths(out_dir):
    d = Path(out_dir)
    return {
        "stl_path": str(d / "model.stl"),
        "step_path": str(d / "model.step"),
        "dxf_path": str(d / "flat.dxf"),
        "flat_svg_path": str(d / "flat.svg"),
        "drawing_path": str(d / "drawing.json"),
        "hl_dir": str(d / "tree"),
        "pick_path": str(d / "pick.bin"),
    }


def clean_outputs(out_dir):
    for name in OUT_FILES:
        try:
            os.remove(os.path.join(out_dir, name))
        except OSError:
            pass
    tree_dir = Path(out_dir) / "tree"
    if tree_dir.is_dir():
        for p in tree_dir.glob("hl_*.stl"):
            try:
                p.unlink()
            except OSError:
                pass


def run_to_dir(code, out_dir):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    meta, err = run_code(code, **output_paths(out_dir))
    if err:
        clean_outputs(out_dir)
    return meta, err


def short_error(err):
    first = (err or "未知错误").strip().splitlines()
    return first[0][:200] if first else "未知错误"


def _fmt_num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    return ("%d" % round(f)) if abs(f - round(f)) < 0.05 else ("%.1f" % f)


def _geom_defect_text(meta):
    if not isinstance(meta, dict):
        return None
    if meta.get("valid") is False:
        return "结果实体未通过几何有效性检查（BRep 无效，可能存在破面或自相交）"
    if meta.get("watertight") is False:
        fe = meta.get("free_edges")
        return ("结果实体不是封闭流形（水密/Watertight 检查发现 %s 条开放边，壳体有缺口或多余片体，"
                "导出的 STL 无法正常切片打印）" % (("%d" % fe) if isinstance(fe, int) else "若干"))
    return None


def _bbox_mismatch(meta, spec):
    spec = spec if isinstance(spec, dict) else {}
    o = spec.get("overall") or {}
    want = [o.get("length"), o.get("width"), o.get("height")]
    b = (meta or {}).get("bbox") or []
    if len(b) < 3 or any(not isinstance(w, (int, float)) or not w for w in want):
        return None
    bad = []
    for name, w, got in zip(("长", "宽", "高"), want, b):
        if abs(float(w) - float(got)) > max(0.6, abs(float(w)) * 0.01):
            bad.append("%s %.1f→%.1f" % (name, float(w), float(got)))
    if not bad:
        return None
    return "模型包围盒与外观方案外形尺寸不一致（%s）" % "，".join(bad)


def _spec_design_issues(spec):
    """外观方案 spec 自身的设计规则检查（PCB 装得进内腔、安装孔不压边、接口位置/高度合理）。"""
    issues = []
    if not isinstance(spec, dict):
        return issues
    o = spec.get("overall") or {}
    try:
        L, W, H = float(o.get("length") or 0), float(o.get("width") or 0), float(o.get("height") or 0)
    except (TypeError, ValueError):
        return issues
    if min(L, W, H) <= 0:
        return issues
    try:
        wall = float(spec.get("wall") or 0)
    except (TypeError, ValueError):
        wall = 0.0
    if not (0 < wall < min(L, W, H) / 2):
        wall = 2.0
    pcb = spec.get("pcb")
    if not isinstance(pcb, dict):
        return issues
    try:
        pl = float(pcb.get("length") or 0)
        pw = float(pcb.get("width") or 0)
        pt = float(pcb.get("thickness") or 1.6)
        ox = float(pcb.get("offset_x") or 0)
        oy = float(pcb.get("offset_y") or 0)
        zb = float(pcb.get("z_bottom") or 0)
    except (TypeError, ValueError):
        return issues
    if not (pl > 0 and pw > 0):
        return issues
    min_gap = 0.3
    tol = 0.05
    in_l, in_w, in_h = L - 2 * wall, W - 2 * wall, H - 2 * wall
    gap_x = (L / 2 - abs(ox) - pl / 2) - wall
    gap_y = (W / 2 - abs(oy) - pw / 2) - wall
    if gap_x < min_gap - tol or gap_y < min_gap - tol:
        issues.append(
            "spec.pcb 电路板 %s×%s（中心偏移 %s, %s）放不进外壳内腔：外壳 %s×%s、壁厚 %s → 内腔 %s×%s，"
            "X 向余量 %s、Y 向余量 %s，至少各需 %.1fmm 装配间隙"
            % (_fmt_num(pl), _fmt_num(pw), _fmt_num(ox), _fmt_num(oy), _fmt_num(L), _fmt_num(W),
               _fmt_num(wall), _fmt_num(in_l), _fmt_num(in_w), _fmt_num(gap_x), _fmt_num(gap_y), min_gap)
        )
    if zb < -tol or zb + pt > in_h + tol:
        issues.append(
            "spec.pcb 电路板高度超出外壳内腔：z_bottom=%s + 板厚 %s → 顶面距内底 %s，而内腔净高只有 %s"
            "（外壳高 %s − 2×壁厚 %s）"
            % (_fmt_num(zb), _fmt_num(pt), _fmt_num(zb + pt), _fmt_num(in_h), _fmt_num(H), _fmt_num(wall))
        )
    holes = [h for h in (pcb.get("mounting_holes") or []) if isinstance(h, dict)]
    bad_holes = []
    for i, h in enumerate(holes):
        try:
            hx, hy = float(h.get("x") or 0), float(h.get("y") or 0)
            hd = float(h.get("d") or 3.2)
        except (TypeError, ValueError):
            continue
        if abs(hx) + hd / 2 > pl / 2 + tol or abs(hy) + hd / 2 > pw / 2 + tol:
            bad_holes.append("#%d (%s, %s) Ø%s" % (i + 1, _fmt_num(hx), _fmt_num(hy), _fmt_num(hd)))
    if bad_holes:
        issues.append(
            "spec.pcb 有安装孔压在/超出电路板边缘（板 %s×%s，孔中心应在 ±%s / ±%s 以内）：%s"
            % (_fmt_num(pl), _fmt_num(pw), _fmt_num(pl / 2), _fmt_num(pw / 2), "、".join(bad_holes[:4]))
        )
    bad_conns = []
    for c in (pcb.get("connectors") or []):
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "接口")
        edge = str(c.get("edge") or "").strip().upper()
        if edge not in ("+X", "-X", "+Y", "-Y"):
            continue
        try:
            pos = float(c.get("pos") or 0)
            cw = float(c.get("w") or 0)
            ch = float(c.get("h") or 0)
            cz = float(c.get("z") or 0)
        except (TypeError, ValueError):
            continue
        along = pw if edge in ("+X", "-X") else pl
        if cw > 0 and abs(pos) + cw / 2 > along / 2 + tol:
            bad_conns.append("%s（%s 边 pos=%s、宽 %s）超出该板边长度 %s"
                             % (name, edge, _fmt_num(pos), _fmt_num(cw), _fmt_num(along)))
        elif ch > 0 and (zb + cz - ch / 2 < -tol or zb + cz + ch / 2 > in_h + tol):
            bad_conns.append("%s（中心高 z_bottom+z=%s、高 %s）超出外壳内腔净高 %s"
                             % (name, _fmt_num(zb + cz), _fmt_num(ch), _fmt_num(in_h)))
    if bad_conns:
        issues.append("spec.pcb 接口位置/高度不合理：" + "；".join(bad_conns[:4]))
    return issues


def _spec_issues(meta, spec, stage="final"):
    """对照外观方案 spec 检查生成几何，返回问题列表（空列表 = 通过）。"""
    issues = []
    if not isinstance(spec, dict) or not isinstance(meta, dict):
        return issues
    bb = _bbox_mismatch(meta, spec)
    if bb:
        issues.append(bb)
    defect = _geom_defect_text(meta)
    if defect:
        issues.append(defect)
    if stage == "concept":
        issues.extend(_spec_design_issues(spec))
    cyl = list(meta.get("cyl") or []) + list(meta.get("arcs") or [])
    round_words = ("按键", "按钮", "圆孔", "圆形", "圆窗", "指示灯", "Ø", "ø", "φ", "圆")
    for f in (spec.get("features") or []):
        if not isinstance(f, dict):
            continue
        face = str(f.get("face") or "").strip().upper()
        if face not in ("+X", "-X", "+Y", "-Y"):
            continue
        name = str(f.get("name") or "")
        w, h = f.get("w"), f.get("h")
        d = f.get("d") if isinstance(f.get("d"), (int, float)) else None
        if d is None:
            if not (isinstance(w, (int, float)) and isinstance(h, (int, float))):
                continue
            if abs(float(w) - float(h)) > 0.2 or not any(k in name for k in round_words):
                continue
            d = float(w)
        d = float(d)
        if d < 1.5:
            continue
        x, z = f.get("x"), f.get("z")
        if not (isinstance(x, (int, float)) and isinstance(z, (int, float))):
            continue
        axis = face[1]
        d_tol = max(0.5, d * 0.03)
        pos_tol = 1.5
        found = False
        for c in cyl:
            if not isinstance(c, dict) or c.get("axis") != axis:
                continue
            try:
                if abs(float(c.get("d")) - d) > d_tol:
                    continue
                cc = c.get("c") or []
                u = float(cc[0]) if axis == "Y" else float(cc[1])
                v = float(cc[2])
            except (TypeError, ValueError, IndexError):
                continue
            if abs(u - float(x)) <= pos_tol and abs(v - float(z)) <= pos_tol:
                found = True
                break
        if not found:
            issues.append(
                "%s：期望在 %s 面 (x=%s, z=%s) 有 Ø%s 圆形开孔/凸台，但模型中没有对应的圆柱特征"
                % (name or "圆特征", face, _fmt_num(x), _fmt_num(z), _fmt_num(d))
            )
    if stage == "final":
        pcb = spec.get("pcb")
        if isinstance(pcb, dict):
            ox = float(pcb.get("offset_x") or 0.0)
            oy = float(pcb.get("offset_y") or 0.0)
            holes = [h for h in (pcb.get("mounting_holes") or []) if isinstance(h, dict)]
            missing = []
            for h in holes:
                try:
                    gx, gy = ox + float(h.get("x") or 0.0), oy + float(h.get("y") or 0.0)
                except (TypeError, ValueError):
                    continue
                ok = False
                for c in cyl:
                    if not isinstance(c, dict) or c.get("axis") != "Z":
                        continue
                    try:
                        cc = c.get("c") or []
                        if abs(float(cc[0]) - gx) <= 1.5 and abs(float(cc[1]) - gy) <= 1.5:
                            ok = True
                            break
                    except (TypeError, ValueError, IndexError):
                        continue
                if not ok:
                    missing.append("(%s, %s)" % (_fmt_num(gx), _fmt_num(gy)))
            if missing:
                issues.append(
                    "spec.pcb 有 %d 个安装孔，其中 %d 个位置在模型里找不到对应的支撑柱/柱孔：%s"
                    % (len(holes), len(missing), "、".join(missing[:6]))
                )
    return issues


def _template_params_text(template_id, template_params):
    if not template_id:
        return ""
    try:
        params = json.loads(template_params or "{}")
    except ValueError:
        params = {}
    if not isinstance(params, dict) or not params:
        return ""
    return "\n\n【当前模型来自参数化模板 %s，模板参数：%s】修改时保留这些参数对应的结构，只改用户要求的部分。\n" % (
        template_id, json.dumps(params, ensure_ascii=False))


def generate_model(message, current_code, category=DEFAULT_CATEGORY, out_dir=None, template_id="", template_params="{}"):
    """对话修改模型。返回 dict: kind=ok|reset|nochange|error。"""
    out_dir = out_dir or config.FILES_DIR / "_staging"
    prev_code = prev_error = None
    last_err = ""
    message = message + _template_params_text(template_id, template_params)
    for _ in range(config.MAX_ATTEMPTS):
        try:
            act = llm_write_code(message, current_code, prev_code, prev_error, category)
        except Exception as e:  # noqa: BLE001
            last_err = str(e) or e.__class__.__name__
            if prev_error:
                return {"kind": "error", "reply": "生成失败：%s" % short_error(last_err), "error": last_err}
            prev_error = "上一次调用没有返回可用结果：%s" % short_error(last_err)
            prev_code = prev_code or ""
            log.warning("对话生成调用异常，重试: %s", short_error(last_err))
            continue
        if act["reset"]:
            p = CATEGORY_PROMPTS.get(category) or CATEGORY_PROMPTS[DEFAULT_CATEGORY]
            return {"kind": "reset", "reply": act["reply"] or ("已恢复%s。" % p["default_name"])}
        if not act["code"]:
            return {"kind": "nochange", "reply": act["reply"] or "这个要求目前做不了，或者没有需要修改的地方。"}
        if act["code"].strip() == (current_code or "").strip():
            return {"kind": "nochange", "reply": act["reply"] or "模型没有变化。"}
        meta, err = run_to_dir(act["code"], out_dir)
        bad_geo = _geom_defect_text(meta) if meta else None
        if bad_geo and not prev_error:
            last_err = bad_geo + "，请检查布尔运算/草图是否自相交或退化、是否存在未闭合的片体"
            prev_code, prev_error = act["code"], last_err
            log.warning("AI 脚本生成无效/非封闭实体，准备自动修正: %s", short_error(last_err))
            continue
        if meta:
            return {"kind": "ok", "code": act["code"], "meta": meta, "reply": act["reply"] or "已按要求修改模型。"}
        last_err = err
        prev_code, prev_error = act["code"], err
        log.warning("AI 脚本执行失败，准备自动修正: %s", short_error(err))
    return {"kind": "error", "reply": "生成的模型执行失败，没有改动：%s" % short_error(last_err), "error": last_err}


def generate_concept(message, category=DEFAULT_CATEGORY, prev=None, out_dir=None):
    """生成外观概念方案。返回 kind=ok(含 code/spec/meta/reply) | nochange | error。"""
    out_dir = out_dir or config.FILES_DIR / "_staging"
    prev_code = prev_error = None
    last_err = ""
    for attempt in range(config.MAX_ATTEMPTS):
        try:
            act = llm_write_concept(message, category, prev, prev_code, prev_error)
        except Exception as e:  # noqa: BLE001
            last_err = str(e) or e.__class__.__name__
            prev_error = "上一次调用没有返回可用结果：%s" % short_error(last_err)
            prev_code = prev_code or ""
            if attempt < config.MAX_ATTEMPTS - 1:
                log.warning("外观方案生成调用异常，重试: %s", short_error(last_err))
                continue
            return {"kind": "error", "reply": "外观方案生成失败：%s" % short_error(last_err), "error": last_err}
        if not act["code"]:
            return {"kind": "nochange", "reply": act["reply"] or "这个需求暂时无法生成外观方案。"}
        meta, err = run_to_dir(act["code"], out_dir)
        if meta:
            issues = _spec_issues(meta, act["spec"], stage="concept")
            if issues and attempt < config.MAX_ATTEMPTS - 1:
                prev_code = act["code"]
                prev_error = ("外观概念与 spec 校验未通过（脚本与 spec 不一致，或 spec 本身存在设计问题）：\n- "
                              + "\n- ".join(issues))
                last_err = prev_error
                log.warning("外观概念与 spec 不一致，准备自动修正: %s", short_error(prev_error))
                continue
            reply = act["reply"] or "已生成外观方案图，请确认。"
            if issues:
                reply += "（注：%s，以外观方案图实际尺寸为准）" % "；".join(issues)
            return {"kind": "ok", "code": act["code"], "spec": act["spec"], "meta": meta, "reply": reply}
        last_err = err
        prev_code, prev_error = act["code"], err
        log.warning("外观概念脚本执行失败，准备自动修正: %s", short_error(err))
    return {"kind": "error", "reply": "外观方案生成失败：%s" % short_error(last_err), "error": last_err}


def generate_final_model(spec, concept_code, prev_model_code=None, category=DEFAULT_CATEGORY, out_dir=None):
    """已确认外观方案 → 最终结构模型。"""
    out_dir = out_dir or config.FILES_DIR / "_staging"
    prompt = build_system_prompt(category) + FINALIZE_SUFFIX
    base_user = (
        "已确认的外观方案 spec：\n```json\n%s\n```\n\n"
        "已确认的外观概念脚本：\n```python\n%s\n```\n\n"
        % (json.dumps(spec or {}, ensure_ascii=False, indent=1), concept_code or "")
    )
    if prev_model_code:
        base_user += (
            "上一版结构模型脚本（当前用户看到的 3D 模型，必须作为修改基准）：\n```python\n%s\n```\n\n"
            "注意：本次是对上一版结构模型的增量修改，只应用外观方案 spec 里本次变更的部分；"
            "用户没要求改的结构与特征（壁厚、螺丝柱、加强筋、倒角、开孔、接口等）全部原样保留，不要重新设计。\n\n"
            % prev_model_code
        )
    base_user += "请生成最终结构模型脚本，输出常规 JSON：{\"reply\": ..., \"code\": ...}。"
    prev_code = prev_error = None
    last_err = ""
    for attempt in range(config.MAX_ATTEMPTS):
        user = base_user
        if prev_error:
            if prev_code:
                user += (
                    "\n\n注意：你上一次输出的结构脚本（见下）不可用（运行失败，或与已确认方案不一致，如外形尺寸、按键/圆孔等特征、PCB 支撑柱缺失，或实体无效/非封闭流形），请修正后重新输出完整 JSON：\n"
                    f"```python\n{prev_code}\n```\n问题：\n{prev_error}"
                )
            else:
                user += "\n\n注意：%s\n请重新输出完整、合法、闭合的 JSON（reply + code）。" % prev_error
        try:
            data = llm_call(
                [{"role": "system", "content": prompt}, {"role": "user", "content": user}],
                max_tokens=7000,
            )
            act = parse_code_action(data)
            if act is None:
                raise ValueError("模型返回格式不对")
        except Exception as e:  # noqa: BLE001
            last_err = str(e) or e.__class__.__name__
            prev_error = "上一次调用没有返回可用结果：%s" % short_error(last_err)
            prev_code = prev_code or ""
            if attempt < config.MAX_ATTEMPTS - 1:
                log.warning("结构模型生成调用异常，重试: %s", short_error(last_err))
                continue
            return {"kind": "error", "reply": "结构模型生成失败：%s" % short_error(last_err), "error": last_err}
        if not act["code"]:
            return {"kind": "nochange", "reply": act["reply"] or "未能生成结构模型。"}
        meta, err = run_to_dir(act["code"], out_dir)
        issues = _spec_issues(meta, spec or {}, stage="final") if meta else []
        if meta and issues and attempt < config.MAX_ATTEMPTS - 1:
            prev_code = act["code"]
            prev_error = "最终结构模型与已确认方案不一致：\n- " + "\n- ".join(issues)
            last_err = prev_error
            log.warning("结构模型与确认方案不一致，准备自动修正: %s", short_error(prev_error))
            continue
        if meta:
            reply = act["reply"] or "已按确认的外观方案生成结构模型。"
            if issues:
                reply += "（注：%s，以实际模型为准）" % "；".join(issues)
            return {"kind": "ok", "code": act["code"], "meta": meta, "reply": reply}
        last_err = err
        prev_code, prev_error = act["code"], err
        log.warning("结构模型脚本执行失败，准备自动修正: %s", short_error(err))
    return {"kind": "error", "reply": "结构模型生成失败：%s" % short_error(last_err), "error": last_err}

