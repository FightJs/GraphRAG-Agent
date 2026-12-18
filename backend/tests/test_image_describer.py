import pytest

from app.services import image_describer


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "image_bytes,key,error_text",
    [
        (b"png", "   \t", "缺少 OpenRouter API Key"),
        (b"", "valid-key", "图片内容为空"),
    ],
)
async def test_describe_rejects_invalid_inputs_without_calling_vlm(
    monkeypatch, image_bytes, key, error_text
):
    async def fail_if_called(*args, **kwargs):
        raise AssertionError("vision_chat must not be called for invalid inputs")

    monkeypatch.setattr(image_describer.vlm_client, "vision_chat", fail_if_called)
    result = await image_describer.describe(image_bytes, "caption", "context", key)

    assert result.status == "failed"
    assert result.error == error_text


@pytest.mark.asyncio
async def test_describe_trims_optional_prompt_context(monkeypatch):
    captured = {}

    async def fake_vision_chat(api_key, **kwargs):
        captured["api_key"] = api_key
        captured.update(kwargs)
        return "描述", "model"

    monkeypatch.setattr(image_describer.vlm_client, "vision_chat", fake_vision_chat)
    result = await image_describer.describe(
        b"png", "  图注  ", " \n  ", " key "
    )

    assert result.status == "ok"
    assert captured["prompt"] == "请描述这张图片。\n已知 caption：图注"
    assert captured["api_key"] == "key"


@pytest.mark.asyncio
async def test_describe_records_elapsed_time_when_vlm_raises(monkeypatch):
    ticks = iter([10.0, 10.125])
    monkeypatch.setattr(image_describer.time, "perf_counter", lambda: next(ticks))

    async def raise_error(*args, **kwargs):
        raise RuntimeError("provider failure")

    monkeypatch.setattr(image_describer.vlm_client, "vision_chat", raise_error)
    result = await image_describer.describe(b"png", "", "", "valid-key")

    assert result.status == "failed"
    assert result.error == "provider failure"
    assert result.latency_ms == 125
