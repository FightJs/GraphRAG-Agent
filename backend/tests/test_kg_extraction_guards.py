"""Regression tests for kg_extraction payload guards and blank chunk handling."""
import json
import pytest

from app.services import kg_extraction, llm_client


def test_sanitize_exclusive_types_ignores_non_list_and_non_dict():
    assert kg_extraction.sanitize_exclusive_types(None) == []
    assert kg_extraction.sanitize_exclusive_types("invalid") == []
    assert kg_extraction.sanitize_exclusive_types({"type": "PERSON"}) == []

    nodes = [
        None,
        "bad-item",
        123,
        {"local_id": "n1", "label": "表格", "type": "table"},
        {"local_id": "n2", "label": "图表", "type": "IMAGE"},
        {"local_id": "n3", "label": "张三", "type": "PERSON"},
    ]
    kept = kg_extraction.sanitize_exclusive_types(nodes)
    assert kept == [{"local_id": "n3", "label": "张三", "type": "PERSON"}]


def test_try_recover_json_handles_non_string():
    assert kg_extraction._try_recover_json(None) is None
    assert kg_extraction._try_recover_json(123) is None
    assert kg_extraction._try_recover_json("   ") is None


def test_merge_chunk_results_guards_malformed_containers_and_attributes():
    chunk_results = [
        None,
        "invalid",
        {
            "nodes": [
                "not-a-dict",
                {"local_id": 0, "label": "Alice", "type": "PERSON", "attributes": ["bad-list"]},
                {"local_id": "n2", "label": "GraphRAG", "type": "PROJECT", "attributes": {"role": "owner"}},
            ],
            "edges": [
                None,
                "not-a-dict",
                {"source": 0, "target": "n2", "relation": "主导"},
            ],
        },
        {"nodes": "not-a-list", "edges": "not-a-list"},
    ]
    merged = kg_extraction._merge_chunk_results(chunk_results)
    assert len(merged["nodes"]) == 2
    alice = next(n for n in merged["nodes"] if n["label"] == "Alice")
    assert alice["attributes"] == {}
    assert len(merged["edges"]) == 1
    assert merged["edges"][0]["relation"] == "主导"


async def test_extract_chunk_guards_malformed_edges_and_non_string_content(monkeypatch):
    async def fake_chat_complete(api_key, messages, **kwargs):
        return json.dumps({
            "nodes": [{"local_id": "n1", "label": "FastAPI", "type": "SKILL"}, "bad"],
            "edges": "not-a-list",
        }), {}

    monkeypatch.setattr(llm_client, "chat_complete", fake_chat_complete)
    res = await kg_extraction._extract_chunk("valid-key", "some text")
    assert len(res["nodes"]) == 1
    assert res["edges"] == []

    async def fake_none_complete(api_key, messages, **kwargs):
        return None, {}

    monkeypatch.setattr(llm_client, "chat_complete", fake_none_complete)
    res2 = await kg_extraction._extract_chunk("valid-key", "some text")
    assert res2 == {"nodes": [], "edges": []}


async def test_extract_kg_rejects_blank_key_and_filters_blank_chunks_before_limit(monkeypatch):
    called_texts: list[str] = []

    async def fake_chat_complete(api_key, messages, **kwargs):
        called_texts.append(messages[1]["content"])
        return json.dumps({"nodes": [], "edges": []}), {}

    monkeypatch.setattr(llm_client, "chat_complete", fake_chat_complete)

    empty_res = await kg_extraction.extract_kg("doc-1", ["real chunk"], "   ")
    assert empty_res["nodes"] == []
    assert empty_res["edges"] == []
    assert called_texts == []

    # 10 leading blank chunks must not consume MAX_CHUNKS_FOR_KG budget
    chunks = ["   \n  "] * 10 + [f"有效分块 {i}" for i in range(4)]
    await kg_extraction.extract_kg("doc-1", chunks, "sk-valid-key")
    assert len(called_texts) == 4
    assert called_texts[0] == "有效分块 0"
