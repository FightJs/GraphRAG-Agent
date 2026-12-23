"""image_router JSON 多花括号扫描、NaN/bool 置信度与空图片字节边界测试。"""
import asyncio
import json

from app.services import image_router


def test_parse_route_json_extracts_valid_dict_amid_braces():
    raw = '分析说明：{参考图1} -> 路由结果：{"decision":"describe","confidence":0.85,"image_kind":"chart","reason":"柱状图"} 备注：{ok}'
    parsed = image_router._parse_route_json(raw)
    assert parsed is not None
    assert parsed["decision"] == "describe"
    assert parsed["confidence"] == 0.85


def test_coerce_decision_rejects_nan_inf_and_bool_confidence():
    for bad in (float("nan"), "NaN", float("inf"), True, False):
        dec = image_router._coerce_decision({
            "decision": "describe",
            "confidence": bad,
            "image_kind": "chart",
            "reason": "test",
        })
        assert dec is not None
        assert dec.confidence == 0.0
        # 必须可安全序列化为标准 JSON
        json.dumps(dec.to_meta(), allow_nan=False)


def test_route_empty_image_bytes_falls_back_to_heuristic(monkeypatch):
    called = False

    async def _fail_if_called(*args, **kwargs):
        nonlocal called
        called = True
        return "{}", "mock"

    monkeypatch.setattr(image_router.vlm_client, "vision_chat", _fail_if_called)
    dec = asyncio.run(image_router.route(b"", "图1 架构图", "", "sk-valid-key", width=400, height=300))
    assert called is False
    assert dec.model == "heuristic"
    assert dec.decision == "describe"
