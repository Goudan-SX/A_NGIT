# -*- coding: utf-8 -*-
"""SiliconFlow 语音识别（XingChenASR）与转写后处理（GLM-Z1）适配。"""
from __future__ import annotations

import json
import re
import uuid
import urllib.error
import urllib.request
from typing import Any

from . import ai_common, config


class SiliconFlowError(RuntimeError):
    pass


def asr_enabled() -> bool:
    return bool(config.ASR_API_KEY)


def postprocess_enabled() -> bool:
    return bool(config.POSTPROCESS_API_KEY)


def share_enabled() -> bool:
    return bool(config.SHARE_API_KEY)


SHARE_SYSTEM_PROMPT = """你是反诈复核员。只输出 JSON：{"risk_score":0到100,"scam_type":"","summary":"","signals":[{"label":"","dimension":"script|financial|info|channel|identity","weight":0,"evidence":""}],"suggestions":[]}。重点关注代收代转、账户备案、验证码、屏幕共享、转账。"""


def _share_chat(text: str) -> dict[str, Any]:
    if not share_enabled():
        raise SiliconFlowError("未配置 SILICONFLOW_SHARE_API_KEY")
    payload = {
        "model": config.SHARE_MODEL,
        "temperature": 0.1,
        "max_tokens": 700,
        "messages": [
            {"role": "system", "content": SHARE_SYSTEM_PROMPT},
            {"role": "user", "content": text[:8000]},
        ],
    }
    request = urllib.request.Request(
        config.SHARE_BASE_URL + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {config.SHARE_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=config.SHARE_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        parsed = ai_common.extract_json(str(content))
        if not parsed:
            raise SiliconFlowError("分担模型结果不是有效 JSON")
        return parsed
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise SiliconFlowError(f"分担模型 HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise SiliconFlowError(f"分担模型请求失败：{exc}") from exc


def share_analyze_text(text: str) -> dict[str, Any]:
    return _share_chat(text)


HUMAN_REPLY_PROMPT = """你是反诈提醒助手。请用自然、像真人朋友一样的中文提醒当前用户，不要写给骗子的话。
必须根据风险分档：
- 70-89 分：开头写“{score}%，已经有些高了，对方可能是「{scam_type}」的诈骗，小心！！！”再用一句话点出对方在诱导什么。
- 90 分及以上：开头写“？！请立刻结束对话，并举报，对方极可能是诈骗分子，请立刻举报”，再补一句不要转账/给验证码。
不要客服模板，不超过120字，只输出提醒正文。"""


def human_reply(text: str, result: dict[str, Any]) -> str:
    """分担模型生成“像真人”的回复，不占用主文本模型。"""
    if not share_enabled():
        raise SiliconFlowError("未配置 SILICONFLOW_SHARE_API_KEY")
    risk_score = int((result or {}).get("risk_score") or 0)
    scam_type = str((result or {}).get("scam_type") or "可疑")
    brief = {
        "scam_type": scam_type,
        "summary": str((result or {}).get("summary") or "")[:300],
    }
    system_prompt = HUMAN_REPLY_PROMPT.replace("{score}", str(risk_score)).replace("{scam_type}", scam_type)
    payload = {
        "model": config.SHARE_MODEL,
        "temperature": 0.7,
        "max_tokens": 260,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "请提醒当前用户，不要回复对方。\n风险分：" + str(result.get("risk_score", 0)) + "\n可疑聊天：\n" + (text or "")[:6000] + "\n判断：" + json.dumps(brief, ensure_ascii=False)},
        ],
    }
    request = urllib.request.Request(
        config.SHARE_BASE_URL + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {config.SHARE_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=config.SHARE_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        content = str(content).strip()
        if risk_score >= 90:
            content = re.sub(r"^\s*\d+%，已经有些高了.*?小心！！！\s*", "", content, flags=re.S)
            if "立刻举报" not in content and "结束对话" not in content:
                content = "？！请立刻结束对话，并举报，对方极可能是诈骗分子，请立刻举报。" + content
        elif risk_score >= 70:
            if "已经有些高了" not in content and "小心" not in content:
                content = f"{risk_score}%，已经有些高了，对方可能是「{scam_type}」的诈骗，小心！！！" + content
        return content[:220].strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise SiliconFlowError(f"建议回复 HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise SiliconFlowError(f"建议回复失败：{exc}") from exc


def status() -> dict[str, Any]:
    return {
        "share_enabled": share_enabled(),
        "share_model": config.SHARE_MODEL,
        "asr_enabled": asr_enabled(),
        "asr_base_url": config.ASR_BASE_URL,
        "asr_model": config.ASR_MODEL,
        "postprocess_enabled": postprocess_enabled(),
        "postprocess_model": config.POSTPROCESS_MODEL,
    }


def transcribe_audio(audio_bytes: bytes, content_type: str = "audio/wav") -> str:
    if not asr_enabled():
        raise SiliconFlowError("未配置 SILICONFLOW_ASR_API_KEY")
    suffix = {
        "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav",
        "audio/x-wav": "wav", "audio/webm": "webm", "audio/ogg": "ogg",
        "audio/mp4": "m4a", "audio/m4a": "m4a", "audio/flac": "flac",
    }.get((content_type or "").split(";")[0].lower(), "wav")
    boundary = "----GuardianSF" + uuid.uuid4().hex
    parts = []
    def field(name: str, value: str) -> None:
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode("utf-8"))
    field("model", config.ASR_MODEL)
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.{suffix}\"\r\nContent-Type: {content_type or 'audio/wav'}\r\n\r\n").encode("utf-8") + audio_bytes + b"\r\n")
    parts.append((f"--{boundary}--\r\n").encode("utf-8"))
    request = urllib.request.Request(
        config.ASR_BASE_URL + "/audio/transcriptions",
        data=b"".join(parts),
        method="POST",
        headers={
            "Authorization": f"Bearer {config.ASR_API_KEY}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.ASR_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise SiliconFlowError(f"ASR HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise SiliconFlowError(f"ASR 请求失败：{exc}") from exc
    text = data.get("text") if isinstance(data, dict) else ""
    if not isinstance(text, str):
        raise SiliconFlowError(f"ASR 返回格式异常：{str(data)[:300]}")
    return text.strip()


def postprocess_transcript(text: str) -> str:
    """用 GLM-Z1 快速校对转写：只纠错/断句，不改原意。"""
    text = (text or "").strip()
    if not text or not postprocess_enabled():
        return text
    payload = {
        "model": config.POSTPROCESS_MODEL,
        "temperature": 0.0,
        "max_tokens": 800,
        "messages": [
            {"role": "system", "content": "你是反诈语音转写校对器。只修正错别字、同音字和断句，保留原意，不添加原文没有的内容；只输出整理后的纯文本。"},
            {"role": "user", "content": text[:8000]},
        ],
    }
    request = urllib.request.Request(
        config.POSTPROCESS_BASE_URL + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {config.POSTPROCESS_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=config.POSTPROCESS_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
        cleaned = str(content).strip()
        return cleaned or text
    except Exception:  # noqa: BLE001 - 后处理失败时保留原始转写
        return text
