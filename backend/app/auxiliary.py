# -*- coding: utf-8 -*-
"""额外处理模型：GLM-Z1-9B（文本推理，不处理图片像素）。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from . import ai_common, config


class AuxiliaryError(RuntimeError):
    pass


def is_enabled() -> bool:
    return bool(config.AUX_API_KEY)


def status() -> dict[str, Any]:
    return {
        "enabled": is_enabled(),
        "provider": "siliconflow-aux",
        "model": config.AUX_MODEL,
        "base_url": config.AUX_BASE_URL,
        "capabilities": ["text", "json", "reasoning"],
        "note": "文本推理/链条挖掘/证据复核；不支持图片像素输入",
    }


def _chat(system: str, user: str, max_tokens: int = 900) -> str:
    if not is_enabled():
        raise AuxiliaryError("未配置 SILICONFLOW_AUX_API_KEY")
    payload = {
        "model": config.AUX_MODEL,
        "temperature": 0.0,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user[:12000]},
        ],
    }
    request = urllib.request.Request(
        config.AUX_BASE_URL + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {config.AUX_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=config.AUX_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        return str(content).strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise AuxiliaryError(f"额外处理模型 HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise AuxiliaryError(f"额外处理模型请求失败：{exc}") from exc


def json_chat(system: str, user: str, max_tokens: int = 900) -> dict[str, Any]:
    content = _chat(system, user, max_tokens=max_tokens)
    data = ai_common.extract_json(content)
    if not data:
        raise AuxiliaryError("额外处理模型返回不是有效 JSON")
    return data


def review_evidence(text: str, result: dict[str, Any]) -> dict[str, Any]:
    """证据门槛复核：是否有原文证据、是否保护性/科普语境、是否该降级。"""
    system = """你是反诈证据审查员。只输出 JSON：
{"verdict":"scam|uncertain|protective","confidence":0到100,"evidence":"原文证据片段","missing_evidence":true或false,"reason":"不超过80字"}。
规则：只有明确诈骗诱导且能引用原文才判 scam；反诈宣传/提醒/科普判 protective；证据不足判 uncertain。"""
    return json_chat(system, "待审文本：\n" + text[:8000] + "\n已有结论：" + json.dumps(result, ensure_ascii=False)[:3000], max_tokens=600)


def clean_ocr_lines(lines: list[str]) -> dict[str, Any]:
    """清理 OCR 行，标记时间戳/UI/保护性语句，供托盘减少误判。"""
    system = """你是聊天 OCR 清洗器。只输出 JSON：
{"lines":[{"text":"","role":"other|self|ui|noise|protective","keep":true或false}],"summary":""}。
去掉时间戳、按钮、输入框、右侧自己的话；反诈提醒/科普标 protective。"""
    return json_chat(system, "OCR 行：\n" + "\n".join(str(x)[:300] for x in lines[:80]), max_tokens=900)


def infer_layout_from_ocr(lines: list[dict[str, Any]], width: int, height: int) -> dict[str, Any]:
    """基于 OCR 行坐标推理联系人/聊天区，不读取图片像素。"""
    system = """你是聊天窗口布局推理器。根据带坐标的 OCR 行，只输出 JSON：
{"contact":"","chat":{"x":0,"y":0,"w":0,"h":0},"confidence":0到1,"reason":""}。
坐标用像素；联系人取聊天头部；聊天区排除左侧列表、输入框。"""
    return json_chat(system, json.dumps({"width": width, "height": height, "lines": lines[:120]}, ensure_ascii=False), max_tokens=700)


def mine_detection_chains(cases: list[dict[str, Any]], rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """从案例/规则中挖掘组合检测链（离线任务）。"""
    system = """你是反诈检测链设计器。只输出 JSON：
{"chains":[{"id":"","name":"","triggers":[""],"behaviors":[""],"risk":"high|critical","score_floor":0,"scam_type":"","evidence_hint":""}]}。
每条链必须包含至少两个独立要素（触发+行为/资金/信息/渠道），避免单关键词。"""
    payload = {"cases": cases[:80], "rules": (rules or [])[:50]}
    return json_chat(system, json.dumps(payload, ensure_ascii=False), max_tokens=1400)
