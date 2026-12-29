# -*- coding: utf-8 -*-
"""LLM 调用与返回 JSON 解析。"""
import json
import logging

import httpx

from . import config
from .categories import DEFAULT_CATEGORY
from .prompts import build_concept_prompt, build_system_prompt

log = logging.getLogger("cadforge.llm")


def _strip_fence(code):
    code = (code or "").strip()
    if code.startswith("```"):
        lines = code.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        code = "\n".join(lines).strip()
    return code


def llm_call(messages, max_tokens=4000, json_mode=True, model=None):
    ai = config.load_ai_config()
    if not ai.get("url") or not ai.get("api_key"):
        raise RuntimeError("AI 接口未配置")
    msgs = list(messages)
    last_exc = None
    for attempt in range(2):
        payload = {
            "model": model or ai.get("model", "deepseek-chat"),
            "messages": msgs,
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post(
                ai["url"],
                headers={"Authorization": "Bearer " + ai["api_key"], "Content-Type": "application/json"},
                json=payload,
                timeout=config.AI_TIMEOUT,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"].get("content") or ""
        except Exception as e:  # 网络/HTTP 异常：重试一次
            last_exc = e
            log.warning("AI 调用失败（第 %d 次）: %s", attempt + 1, str(e)[:160])
            if attempt == 0:
                continue
            raise RuntimeError("AI 接口调用失败：%s" % (str(e)[:120] or e.__class__.__name__)) from e
        try:
            i, j = content.find("{"), content.rfind("}")
            if i < 0 or j <= i:
                raise ValueError("模型返回不是 JSON")
            try:
                obj = json.loads(content[i : j + 1])
            except ValueError:
                obj, _ = json.JSONDecoder().raw_decode(content[i:])
            if not isinstance(obj, dict):
                raise ValueError("模型返回不是 JSON 对象")
            return obj
        except ValueError as e:
            last_exc = e
            if attempt == 0:
                log.warning("AI 返回 JSON 无法解析，准备重新生成: %s", str(e)[:120])
                msgs = list(messages) + [
                    {"role": "assistant", "content": content[:1200]},
                    {"role": "user", "content": "上面的 JSON 输出不合法或不完整（%s）。请重新输出完整、合法、闭合的 JSON 对象："
                                                "不要截断，不要省略内容，不要在 JSON 前后添加任何文字。" % str(e)[:120]},
                ]
                continue
            raise
    raise RuntimeError("AI 返回解析失败：%s" % last_exc)


def parse_code_action(data):
    if not isinstance(data, dict):
        return None
    reply = str(data.get("reply") or "").strip()[:800]
    reset = bool(data.get("reset"))
    code = data.get("code") or ""
    if not isinstance(code, str):
        code = ""
    return {"reply": reply, "code": _strip_fence(code), "reset": reset}


def parse_concept_action(data):
    act = parse_code_action(data)
    if act is None:
        return None
    spec = data.get("spec")
    if not isinstance(spec, dict):
        spec = {}
    return {"reply": act["reply"], "code": act["code"], "spec": spec}


def llm_write_code(message, current_code, prev_code=None, prev_error=None, category=DEFAULT_CATEGORY):
    user = f"当前脚本：\n```python\n{current_code}\n```\n\n用户指令：{message}"
    if prev_error:
        user += (
            "\n\n注意：你上一次输出的脚本（见下）运行失败或几何校验未通过，请修正后重新输出完整的 JSON"
            "（code 为修正后的完整脚本）：\n"
            f"```python\n{prev_code}\n```\n错误信息：\n{prev_error}"
        )
    data = llm_call(
        [{"role": "system", "content": build_system_prompt(category)}, {"role": "user", "content": user}]
    )
    act = parse_code_action(data)
    if act is None:
        raise ValueError("模型返回格式不对")
    return act


def llm_write_concept(message, category=DEFAULT_CATEGORY, prev=None, prev_code=None, prev_error=None):
    if prev is not None and prev.get("mode") == "model":
        user = (
            "当前外观方案 spec（最近一次确认的方案，若为 {} 表示之前未走外观方案流程）：\n```json\n%s\n```\n\n"
            "当前 3D 模型脚本（用户此刻看到的模型）：\n```python\n%s\n```\n\n"
            "用户对当前模型的修改要求：%s\n\n"
            "请做增量修改，不要重新设计一个不同的产品：只改用户提到的尺寸/特征，"
            "其余外形、开孔、接口、PCB、颜色、材质、说明等全部保留；用户没提到的外观细节以当前 3D 模型脚本为准。"
            "spec 必须完整（保留的旧内容 + 本次改动），外观概念脚本由当前 3D 模型脚本按本次改动修改得到并与 spec 一致。"
            "输出完整 JSON（reply + spec + code）。"
            % (prev.get("spec") or "{}", prev.get("code") or "", message)
        )
    elif prev is not None:
        user = (
            "上一版外观方案 spec：\n```json\n%s\n```\n\n"
            "上一版外观概念脚本：\n```python\n%s\n```\n\n"
            "用户对外观方案的修改意见：%s\n请在此基础上更新外观方案，只改用户提到的部分，输出完整 JSON（reply + spec + code）。"
            % (prev.get("spec") or "{}", prev.get("code") or "", message)
        )
    else:
        user = f"用户需求：{message}\n\n请输出外观概念方案 JSON（reply + spec + code）。"
    if prev_error:
        if prev_code:
            user += (
                "\n\n注意：你上一次输出的外观方案（脚本见下）不可用：运行失败、脚本与 spec 不一致、实体非封闭，"
                "或 spec 本身存在设计问题（如 PCB 放不进内腔/安装孔超出板边，此时同时修正 spec 与脚本），"
                "请修正后重新输出完整的 JSON（reply + spec + code）：\n"
                f"```python\n{prev_code}\n```\n错误信息：\n{prev_error}"
            )
        else:
            user += "\n\n注意：%s\n请重新输出完整、合法、闭合的 JSON（reply + spec + code）。" % prev_error
    data = llm_call(
        [{"role": "system", "content": build_concept_prompt(category)}, {"role": "user", "content": user}],
        max_tokens=8000,
    )
    act = parse_concept_action(data)
    if act is None:
        raise ValueError("模型返回格式不对")
    return act


def llm_vision(prompt, image_data_url, system=None, max_tokens=600, json_mode=False):
    """多模态视觉调用：image_data_url 形如 data:image/png;base64,...；返回解析后的 JSON 对象。

    使用配置中的 vision_model（未配置时沿用 model）。部分视觉模型不支持 response_format，默认关闭 json_mode。"""
    ai = config.load_ai_config()
    if not ai.get("url") or not ai.get("api_key"):
        raise RuntimeError("AI 接口未配置")
    content = [{"type": "text", "text": prompt}]
    if image_data_url:
        content.append({"type": "image_url", "image_url": {"url": image_data_url}})
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": content})
    model = ai.get("vision_model") or ai.get("model")
    try:
        return llm_call(messages, max_tokens=max_tokens, json_mode=json_mode, model=model)
    except RuntimeError as e:
        msg = str(e)
        if "接口未配置" in msg:
            raise
        raise RuntimeError("视觉模型调用失败（请确认已配置的 AI 接口与模型支持图片输入）：%s" % msg[:160]) from e
