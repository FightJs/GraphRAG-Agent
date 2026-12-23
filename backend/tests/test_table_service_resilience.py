"""table_service 代码围栏 JSON、非字典 JSON、parse_meta=None、非数字 table_id 与 bool page_idx 回归测试。"""
import asyncio

from app.services import table_service


DOC_ID = "b2c3d4e5-1111-2222-3333-444455556666"


def test_maybe_repair_and_summarize_accept_markdown_fences_and_reject_non_dict(monkeypatch):
    async def _fake_chat(api_key, messages, **kwargs):
        system = messages[0]["content"]
        if "表格修复助手" in system:
            return '```json\n{"headers": [["指标", "值"]], "rows": [["准确率", "95%"], ["召回率", "92%"]]}\n```', {}
        return '```json\n{"summary": "准确率达到 95%。", "key_entities": ["准确率"], "answer_hints": ["数值查询"]}\n```', {}

    monkeypatch.setattr(table_service.llm_client, "chat_complete", _fake_chat)

    broken = table_service.parse_table({"type": "table", "content": "指标: 准确率 95%", "page_idx": True}, DOC_ID, 0)
    assert broken["page_idx"] is None
    assert broken["parse_meta"]["parser"] == "failed"

    repaired = asyncio.run(table_service.maybe_repair_table(broken, "sk-test"))
    assert repaired["parse_meta"]["parser"] == "llm_repair"
    assert repaired["headers"] == [["指标", "值"]]
    assert repaired["rows"] == [["准确率", "95%"], ["召回率", "92%"]]

    summarized = asyncio.run(table_service.summarize(repaired, "sk-test"))
    assert summarized["summary_status"] == "ok"
    assert "95%" in summarized["summary"]

    async def _non_dict_chat(api_key, messages, **kwargs):
        return '["not-a-dict"]', {}

    monkeypatch.setattr(table_service.llm_client, "chat_complete", _non_dict_chat)
    failed_sum = asyncio.run(table_service.summarize(dict(repaired), "sk-test"))
    assert failed_sum["summary_status"] == "failed"


def test_parse_meta_none_and_non_numeric_table_id_do_not_crash():
    rec = {
        "table_id": "tbl_custom_nonnumeric",
        "headers": [["列A", "列B"]],
        "rows": [["1", "2"], ["3", "4"]],
        "n_rows": 2,
        "n_cols": 2,
        "parse_meta": None,
        "summary": "示例",
        "summary_status": "ok",
    }
    assert table_service._should_summarize(rec) is True
    kg = table_service.attach_to_kg({"doc_id": DOC_ID, "nodes": [], "edges": []}, [rec], DOC_ID, "demo.pdf")
    table_nodes = [n for n in kg["nodes"] if n["type"] == "TABLE"]
    assert len(table_nodes) == 1
    assert table_nodes[0]["id"] == table_service.make_table_node_id(DOC_ID, 0)
