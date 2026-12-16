"""OpenRouter Vision Chat 客户端 — SPEC §6.2 / §8"""
from __future__ import annotations

import base64
import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class VlmError(Exception):
    pass


def encode_image_data_url(image_bytes: bytes, mime: str = "image/png") -> str:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


async def vision_chat(
    api_key: str,
    *,
    image_bytes: bytes,
    prompt: str,
    mime: str = "image/png",
    max_tokens: int = 200,
    temperature: float = 0.2,
    model: str | None = None,
    system: str | None = None,
    timeout: float = 60.0,
) -> tuple[str, str]:
    """OpenAI 兼容 vision chat。返回 (content, model)。日志禁止完整 base64。"""
    if not api_key:
        raise VlmError("缺少 OpenRouter API Key")
    model_name = model or settings.VLM_MODEL
    data_url = encode_image_data_url(image_bytes, mime=mime)
    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append(
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        }
    )
    payload = {
        "model": model_name,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            if resp.status_code >= 400:
                # 不记录 body 中可能的 base64
                raise VlmError(f"VLM HTTP {resp.status_code}")
            try:
                data = resp.json()
            except ValueError as exc:
                raise VlmError(f"VLM 响应不是合法 JSON: {exc}") from exc
    except httpx.HTTPError as exc:
        raise VlmError(f"VLM 请求失败: {exc}") from exc

    if not isinstance(data, dict):
        raise VlmError("VLM 响应格式错误")

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise VlmError("VLM 响应缺少有效 choices")
    raw_message = choices[0].get("message")
    message = raw_message if isinstance(raw_message, dict) else {}
    content = message.get("content")
    if content is None:
        content = ""
    elif isinstance(content, list):
        # OpenRouter 有时返回 content parts
        parts: list[str] = []
        for part in content:
            if part is None:
                continue
            if isinstance(part, dict):
                text_val = part.get("text")
                if text_val is not None:
                    parts.append(str(text_val))
            else:
                parts.append(str(part))
        content = "".join(parts)
    used_model = data.get("model") or model_name
    return str(content), str(used_model)
