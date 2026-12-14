"""Unit tests for kg_extraction JSON truncation recovery and chunk merging."""
from app.services import kg_extraction


def test_try_recover_json_handles_unclosed_truncated_nodes():
    truncated = (
        '{"nodes": ['
        '{"local_id": "n1", "label": "张三", "type": "PERSON", "attributes": {"role": "架构师"}}, '
        '{"local_id": "n2", "label": "Python", "type": "SKILL", "attributes": {"level": "精通"}}, '
        '{"local_id": "n3", "label": "截断到一半'
    )
    recovered = kg_extraction._try_recover_json(truncated)
    assert recovered is not None
    assert [n["label"] for n in recovered["nodes"]] == ["张三", "Python"]
    assert recovered["edges"] == []


def test_try_recover_json_handles_nested_brackets_in_nodes_and_truncated_edges():
    truncated = (
        '{"nodes": ['
        '{"local_id": "n1", "label": "项目[一期]", "type": "PROJECT", "attributes": {"tags": ["RAG", "KG"]}}, '
        '{"local_id": "n2", "label": "FastAPI", "type": "SKILL", "attributes": {}}'
        '], "edges": ['
        '{"source": "n1", "target": "n2", "relation": "使用"}, '
        '{"source": "n1", "target": "n'
    )
    recovered = kg_extraction._try_recover_json(truncated)
    assert recovered is not None
    assert [n["label"] for n in recovered["nodes"]] == ["项目[一期]", "FastAPI"]
    assert len(recovered["edges"]) == 1
    assert recovered["edges"][0]["relation"] == "使用"


def test_merge_chunk_results_merges_nonempty_attributes_across_chunks():
    chunk_results = [
        {
            "nodes": [
                {
                    "local_id": "n1",
                    "label": "张三",
                    "type": "PERSON",
                    "attributes": {"role": "后端工程师", "city": ""},
                }
            ],
            "edges": [],
        },
        {
            "nodes": [
                {
                    "local_id": "n1",
                    "label": "张三",
                    "type": "PERSON",
                    "attributes": {"role": "实习生", "city": "上海", "experience_years": 5},
                }
            ],
            "edges": [],
        },
    ]
    merged = kg_extraction._merge_chunk_results(chunk_results)
    assert len(merged["nodes"]) == 1
    attrs = merged["nodes"][0]["attributes"]
    # Existing non-empty attribute is preserved; missing/empty ones are filled in
    assert attrs["role"] == "后端工程师"
    assert attrs["city"] == "上海"
    assert attrs["experience_years"] == 5
