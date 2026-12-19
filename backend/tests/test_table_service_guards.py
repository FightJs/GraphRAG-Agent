import json
from unittest.mock import AsyncMock

import pytest

from app.config import settings
from app.services import llm_client, media_store, table_service


def test_load_table_returns_none_for_non_dict_json(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    doc_id = "doc12345"
    table_id = "tbl_doc12345_0000"
    path = media_store.table_json_path(doc_id, table_id)
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text("[]", encoding="utf-8")
    assert table_service.load_table(doc_id, table_id) is None

    path.write_text('"scalar"', encoding="utf-8")
    assert table_service.load_table(doc_id, table_id) is None

    path.write_text('{"table_id": "ok"}', encoding="utf-8")
    assert table_service.load_table(doc_id, table_id) == {"table_id": "ok"}


@pytest.mark.asyncio
async def test_summarize_samples_large_table_even_with_md_source(monkeypatch):
    captured = {}

    async def _fake_chat(api_key, messages, **kwargs):
        captured["prompt"] = messages[1]["content"]
        return json.dumps({"summary": "大表摘要", "key_entities": "单实体", "answer_hints": "趋势如何"}), {}

    monkeypatch.setattr(llm_client, "llm_available", lambda key: True)
    monkeypatch.setattr(llm_client, "chat_complete", _fake_chat)

    rows = [[f"row_{i}", str(i)] for i in range(settings.TABLE_MAX_ROWS_FOR_FULL_PROMPT + 5)]
    record = {
        "table_id": "tbl_big",
        "headers": [["name", "val"]],
        "rows": rows,
        "n_rows": len(rows),
        "n_cols": 2,
        "md_source": "| name | val |\n| --- | --- |\n" + "\n".join(f"| r{i} | {i} |" for i in range(len(rows))),
        "parse_meta": {},
    }
    out = await table_service.summarize(record, "sk-test")
    assert out["summary_status"] == "ok"
    assert "（以下为部分行）" in captured["prompt"]
    assert f"row_{len(rows) - 1}" in captured["prompt"]
    assert out["key_entities"] == ["单实体"]
    assert "answer_hints" not in out["parse_meta"]


@pytest.mark.asyncio
async def test_summarize_handles_non_dict_llm_response(monkeypatch):
    monkeypatch.setattr(llm_client, "llm_available", lambda key: True)
    monkeypatch.setattr(llm_client, "chat_complete", AsyncMock(return_value=('["not", "dict"]', {})))
    record = {
        "table_id": "tbl_bad",
        "headers": [["a", "b"]],
        "rows": [["1", "2"], ["3", "4"]],
        "n_rows": 2,
        "n_cols": 2,
        "parse_meta": {},
    }
    out = await table_service.summarize(record, "sk-test")
    assert out["summary_status"] == "failed"
    assert out["summary"] == ""
    assert out["key_entities"] == []
