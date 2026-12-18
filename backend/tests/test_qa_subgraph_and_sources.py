from app.services.qa_service import _hit_to_source, _select_kg_for_question


def test_hit_to_source_handles_non_numeric_and_none_page_idx():
    assert _hit_to_source({"page_idx": "unknown", "text": "abc"}, "d1", "doc.pdf")["page"] == 1
    assert _hit_to_source({"page_idx": None, "text": "abc"}, "d1", "doc.pdf")["page"] == 1
    assert _hit_to_source({"page_idx": "2", "text": "abc"}, "d1", "doc.pdf")["page"] == 3
    assert _hit_to_source({"page_idx": 0, "text": "abc"}, "d1", "doc.pdf")["page"] == 1


def test_select_kg_for_question_normalizes_int_and_mixed_ids_and_skips_missing_id():
    kg = {
        "nodes": [
            {"label": "无效节点"},
            {"id": 1, "label": "GraphRAG", "type": "PROJECT", "attributes": {}},
            {"id": 2, "label": "Python", "type": "SKILL", "attributes": {}},
            {"id": 3, "label": "FastAPI", "type": "SKILL", "attributes": {}},
            {"id": 4, "label": "孤立节点", "type": "OTHER", "attributes": {}},
        ],
        "edges": [
            {"source": 1, "target": "2", "relation": "使用"},
            {"source": "2", "target": 3, "relation": "配套"},
        ],
    }

    subgraph = _select_kg_for_question(kg, "GraphRAG 用了什么技术")
    node_ids = [n["id"] for n in subgraph["nodes"]]
    assert node_ids == [1, 2, 3]
    assert len(subgraph["edges"]) == 2
