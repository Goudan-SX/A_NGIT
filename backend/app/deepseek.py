"""DeepSeek V4.1 Flash 适配层。

官方模型名：deepseek-flash
能力：原生文本 + 图像理解，1M 上下文。
接口：OpenAI 兼容的 /chat/completions。
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Any

from . import ai_common, ai_policy, config, runtime_ai


class DeepSeekError(RuntimeError):
    """DeepSeek 调用失败。"""


def _cfg() -> dict[str, Any]:
    return runtime_ai.resolve()


def is_enabled() -> bool:
    cfg = _cfg()
    if not cfg.get("api_key"):
        return False
    if runtime_ai.has_override():
        return True
    return bool(config.DEEPSEEK_ENABLED) and ai_policy.deepseek_allowed()


def status() -> dict[str, Any]:
    cfg = _cfg()
    source = cfg.get("source", "env")
    provider = "custom" if source == "user" else "deepseek"
    note = "已启用 DeepSeek V4.1 Flash（文本 + 视觉）"
    if source == "user":
        note = f"已启用用户 API（{provider} · {cfg.get('model')}）"
    elif not is_enabled():
        note = ("机器未授权或请求非本机，外部模型已关闭" if config.DEEPSEEK_ENABLED
                else "未配置 DEEPSEEK_API_KEY")
    return {
        "enabled": is_enabled(),
        "provider": provider,
        "source": source,
        "base_url": cfg.get("base_url"),
        "model": cfg.get("model"),
        "vision_model": cfg.get("vision_model"),
        "capabilities": ["text", "image"],
        "note": note,
    }


def _post(payload: dict[str, Any]) -> str:
    cfg = _cfg()
    if not is_enabled():
        raise DeepSeekError("未配置可用的 AI 接口")
    url = runtime_ai.chat_completions_url(cfg["base_url"])
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {cfg['api_key']}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=cfg.get("timeout") or config.DEEPSEEK_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise DeepSeekError(f"DeepSeek HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise DeepSeekError(f"DeepSeek 请求失败：{exc}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise DeepSeekError(f"DeepSeek 返回格式异常：{str(data)[:300]}") from exc
    if isinstance(content, list):
        content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
    return str(content)


TEXT_SYSTEM_PROMPT = """你是一名专业的反诈分析师。请分析用户提供的聊天文本，识别诈骗风险。
只输出 JSON，不要输出 Markdown 或多余解释，结构如下：
{
  "risk_score": 0到100的整数,
  "scam_type": "诈骗类型，如刷单返利/冒充客服退款/冒充公检法/虚假投资理财/网络贷款/杀猪盘/游戏交易/信息窃取",
  "summary": "不超过100字的结论",
  "signals": [{"label": "风险点", "dimension": "script|financial|info|channel|identity", "weight": 0到30, "evidence": "原文片段"}],
  "suggestions": ["处置建议"]
}
评分维度：话术操控20分、资金诱导30分、信息窃取25分、渠道异常15分、身份伪装10分。
如果文本是科普或提醒性质，请降低评分。"""

VISION_PROMPT = """你是反诈多模态分析助手。请识别这张聊天截图/二维码/转账凭证/名片中的信息，并判断诈骗风险。
只输出 JSON，不要输出 Markdown，结构如下：
{
  "ocr_text": "图片中的完整文字，尽量逐字转写",
  "risk_score": 0到100的整数,
  "scam_type": "诈骗类型",
  "summary": "不超过100字的结论",
  "signals": [{"label": "风险点", "dimension": "script|financial|info|channel|identity", "weight": 0到30, "evidence": "图片中的依据"}],
  "suggestions": ["处置建议"]
}
重点关注：转账/垫付、验证码、屏幕共享、二维码收款、伪造官方页面、身份证银行卡照片、陌生链接。"""

LAYOUT_PROMPT = """你是聊天窗口布局分析器。识别这张聊天软件截图中的两个区域，只输出 JSON，不要 Markdown。
坐标使用 0 到 1 的相对比例，相对于整张图片；左上角为 (0,0)。
{
  "contact": {"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0},
  "contact_text": "聊天区顶部显示的对方名称/ID，不要取窗口标题或当前登录用户昵称",
  "chat": {"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0},
  "confidence": 0到1
}
contact = 聊天内容区左上角的对方名称/ID 区域；
chat = 当前聊天消息主区域，必须排除左侧会话列表、搜索栏、顶部工具栏、底部输入框和发送按钮。
如果无法判断，confidence 返回 0。"""


CONTACT_PROMPT = """只读取这张聊天窗口顶部区域中的“对方名称/ID”文字。
不要输出窗口标题、当前登录用户昵称、状态点、时间或图标。
只输出对方名称/ID 原文；如果是 ~ 就输出 ~；无法识别则输出空字符串。"""


def analyze_text(text: str, model: str | None = None) -> dict[str, Any]:
    payload = {
        "model": model or _cfg()["model"],
        "temperature": 0.1,
        "max_tokens": 900,
        "messages": [
            {"role": "system", "content": TEXT_SYSTEM_PROMPT},
            {"role": "user", "content": text[:12000]},
        ],
    }
    data = ai_common.extract_json(_post(payload))
    if not data:
        raise DeepSeekError("DeepSeek 文本结果不是有效 JSON")
    return data


REVIEW_PROMPT = """你是反诈复核员。系统在数据库中命中了一个相似案例，请复核用户文本是否与该案例一致，并给出最终风险判断。
只输出 JSON，不要输出 Markdown，结构如下：
{
  "confirmed": true或false,
  "confidence": 0到100的整数,
  "risk_score": 0到100的整数,
  "scam_type": "诈骗类型",
  "summary": "不超过100字的复核结论",
  "signals": [{"label": "风险点", "dimension": "script|financial|info|channel|identity", "weight": 0到30, "evidence": "原文片段"}],
  "suggestions": ["处置建议"]
}
如果用户文本与案例一致，confirmed=true；如果只是相似但风险较低，confirmed=false 并给出较低评分。"""


def review_text(text: str, case: dict[str, Any]) -> dict[str, Any]:
    case_brief = {
        "title": case.get("title"),
        "category": case.get("category"),
        "content": str(case.get("content", ""))[:2000],
        "risk_score": case.get("risk_score"),
        "scam_type": case.get("scam_type"),
        "summary": case.get("summary"),
    }
    payload = {
        "model": _cfg()["model"],
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": REVIEW_PROMPT},
            {
                "role": "user",
                "content": "【数据库案例】" + json.dumps(case_brief, ensure_ascii=False)
                + "\n【用户文本】" + text[:12000],
            },
        ],
    }
    data = ai_common.extract_json(_post(payload))
    if not data:
        raise DeepSeekError("DeepSeek 复核结果不是有效 JSON")
    return data


IMAGE_GROUP_PROMPT = """你是多图联合反诈分析员。用户同时上传了多张图片，系统已分别提取每张图片的 OCR 文本、单图风险点和摘要。
请横向比对所有图片，判断它们是否属于同一诈骗场景、是否互相印证、是否存在矛盾，并给出整体结论。
只输出 JSON，不要输出 Markdown，结构如下：
{
  "risk_score": 0到100的整数,
  "scam_type": "诈骗类型",
  "summary": "不超过120字的整体结论，必须说明多图之间的关联",
  "signals": [{"label": "风险点", "dimension": "script|financial|info|channel|identity", "weight": 0到30, "evidence": "对应图片/文字依据"}],
  "suggestions": ["处置建议"],
  "relationships": ["图片1的转账凭证与图片2的客服话术互相印证", "图片3的二维码与图片1的收款方一致"],
  "image_findings": [{"index": 1, "role": "该图在骗局中的角色", "risk_points": ["该图的关键风险点"]}]
}
重点关注：多张图是否构成完整诈骗链路、金额/账号/二维码/客服身份是否前后一致、是否存在伪造与矛盾。"""


def analyze_image_group(text: str, note: str, images: list[dict[str, Any]]) -> dict[str, Any]:
    payload = {
        "model": _cfg()["model"],
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": IMAGE_GROUP_PROMPT},
            {
                "role": "user",
                "content": "【用户文本】" + (text or "（无）")[:4000]
                + "\n【用户备注】" + (note or "（无）")[:500]
                + "\n【图片信息】" + json.dumps(images, ensure_ascii=False)[:16000],
            },
        ],
    }
    data = ai_common.extract_json(_post(payload))
    if not data:
        raise DeepSeekError("DeepSeek 多图联合结果不是有效 JSON")
    return data


def analyze_image(image_bytes: bytes, content_type: str) -> dict[str, Any]:
    data_url = f"data:{content_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    payload = {
        "model": _cfg()["vision_model"],
        "temperature": 0.1,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    data = ai_common.extract_json(_post(payload))
    if not data:
        raise DeepSeekError("DeepSeek 视觉结果不是有效 JSON")
    return data

def analyze_chat_layout(image_bytes: bytes, content_type: str = "image/png") -> dict[str, Any]:
    """用视觉模型识别聊天主区域和联系人区域，返回归一化坐标。"""
    data_url = f"data:{content_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    payload = {
        "model": _cfg()["vision_model"],
        "temperature": 0.0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": LAYOUT_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    data = ai_common.extract_json(_post(payload))
    if not data:
        raise DeepSeekError("DeepSeek 布局识别结果不是有效 JSON")
    return data

def read_contact_name(image_bytes: bytes, content_type: str = "image/png") -> str:
    data_url = f"data:{content_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    payload = {
        "model": _cfg()["vision_model"],
        "temperature": 0.0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": CONTACT_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    return (_post(payload) or "").strip().strip('"').strip()[:120]
