"""DeepSeek LLM 客户端 — OpenAI 兼容 Chat Completions 接口"""
import json
from typing import AsyncGenerator

import httpx

from app.config import settings


def llm_available(api_key: str | None) -> bool:
    return isinstance(api_key, str) and bool(api_key.strip())


def _require_api_key(api_key: str | None) -> str:
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("缺少 DeepSeek API Key")
    return api_key.strip()


def _normalize_content(raw) -> str:
    if raw is None:
        return ""
    if isinstance(raw, list):
        parts: list[str] = []
        for item in raw:
            if isinstance(item, dict):
                text = item.get("text")
                if text is not None:
                    parts.append(str(text))
            elif item is not None:
                parts.append(str(item))
        return "".join(parts)
    return str(raw)


async def chat_complete(api_key: str, messages: list[dict], temperature: float = 0.2, max_tokens: int = 2048,
                         response_format_json: bool = False) -> tuple[str, dict]:
    """非流式调用，返回 (content, {input_tokens, output_tokens})"""
    cleaned_key = _require_api_key(api_key)
    payload: dict = {
        "model": "deepseek-chat",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if response_format_json:
        payload["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {cleaned_key}"},
            json=payload,
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError as exc:
            raise ValueError(f"LLM 返回非 JSON 响应: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("LLM 响应格式无效")
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("LLM 响应缺少 choices")
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    content = _normalize_content(message.get("content"))
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return content, {
        "input_tokens": usage.get("prompt_tokens", 0) or 0,
        "output_tokens": usage.get("completion_tokens", 0) or 0,
    }


async def chat_stream(api_key: str, messages: list[dict], temperature: float = 0.3, max_tokens: int = 2048) -> AsyncGenerator[dict, None]:
    """流式调用，逐个 yield {"delta": str} 或最终 {"done": True, "usage": {...}}"""
    cleaned_key = _require_api_key(api_key)
    payload = {
        "model": "deepseek-chat",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    input_tokens_est = sum(
        len(str(m.get("content") or "")) for m in messages if isinstance(m, dict)
    ) // 2
    output_chars = 0
    async with httpx.AsyncClient(timeout=90.0) as client:
        async with client.stream(
            "POST",
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {cleaned_key}"},
            json=payload,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    continue
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(chunk, dict):
                    continue
                choices = chunk.get("choices")
                if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                    continue
                delta_obj = choices[0].get("delta")
                if not isinstance(delta_obj, dict):
                    continue
                delta = _normalize_content(delta_obj.get("content"))
                if delta:
                    output_chars += len(delta)
                    yield {"delta": delta}
    yield {"done": True, "usage": {"input_tokens": input_tokens_est, "output_tokens": output_chars}}
