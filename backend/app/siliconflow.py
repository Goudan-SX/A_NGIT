# -*- coding: utf-8 -*-
"""SiliconFlow 语音识别（XingChenASR）与转写后处理（GLM-Z1）适配。"""
from __future__ import annotations

import json
import uuid
import urllib.error
import urllib.request
from typing import Any

from . import config


class SiliconFlowError(RuntimeError):
    pass


def asr_enabled() -> bool:
    return bool(config.ASR_API_KEY)


def postprocess_enabled() -> bool:
    return bool(config.POSTPROCESS_API_KEY)


def status() -> dict[str, Any]:
    return {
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
