"""Regression tests for qa_service._tokenize and _retrieve_chunks."""
from app.services import qa_service


def test_tokenize_lowercases_ascii_and_strips_cjk_punctuation():
    tokens = qa_service._tokenize("FastAPI与GraphRAG，是什么？")
    assert "fastapi" in tokens
    assert "graphrag" in tokens
    assert "什么" in tokens
    assert all("？" not in t and "，" not in t for t in tokens)
    assert qa_service._tokenize("") == []


def test_retrieve_chunks_case_insensitive_and_guards_malformed_chunks():
    chunks = [
        None,
        "bad-entry",
        {"page_idx": 0},  # missing text
        {"text": None, "page_idx": 1},  # None text
        {"text": "无关段落内容", "page_idx": 2},
        {"text": "系统后端使用 FastAPI 构建异步接口。", "page_idx": 3},
    ]
    picked = qa_service._retrieve_chunks("fastapi接口？", chunks, top_k=2)
    assert picked[0]["page_idx"] == 3
    assert len(picked) == 1 or picked[0]["page_idx"] == 3


def test_retrieve_chunks_handles_non_positive_top_k():
    chunks = [{"text": "FastAPI 接口", "page_idx": 0}]
    assert qa_service._retrieve_chunks("FastAPI", chunks, top_k=0) == []
    assert qa_service._retrieve_chunks("FastAPI", chunks, top_k=-1) == []


def test_select_kg_for_question_matches_ascii_case_insensitively():
    kg = {
        "nodes": [{"id": "n1", "label": "FastAPI框架", "type": "SKILL", "attributes": {}}],
        "edges": [],
    }
    sub = qa_service._select_kg_for_question(kg, "请问fastapi怎么用？")
    assert [n["id"] for n in sub["nodes"]] == ["n1"]
