"""kg_extraction JSON 围栏/嵌套数组恢复与 local_id=0 映射回归测试。"""
from app.services import kg_extraction


def test_try_recover_json_handles_markdown_fences_and_nested_lists():
    fenced = """```json
{
  "nodes": [
    {"local_id": "n1", "label": "FastAPI", "type": "SKILL", "attributes": {"tags": ["web", "async"]}},
    {"local_id": "n2", "label": "Python", "type": "SKILL", "attributes": {"versions": ["3.11", "3.12"]}}
  ],
  "edges": [
    {"source": "n1", "target": "n2", "relation": "基于"}
  ]
}
```"""
    recovered = kg_extraction._try_recover_json(fenced)
    assert recovered is not None
    assert len(recovered["nodes"]) == 2
    assert recovered["nodes"][0]["attributes"]["tags"] == ["web", "async"]
    assert len(recovered["edges"]) == 1


def test_try_recover_json_handles_truncated_array_with_nested_lists():
    truncated = """```json
{
  "nodes": [
    {"local_id": "n1", "label": "GraphRAG", "type": "PROJECT", "attributes": {"stack": ["Milvus", "FastAPI"]}},
    {"local_id": "n2", "label": "截断节点", "type": "OTHER", "attributes": {"items": ["x"
"""
    recovered = kg_extraction._try_recover_json(truncated)
    assert recovered is not None
    assert len(recovered["nodes"]) == 1
    assert recovered["nodes"][0]["label"] == "GraphRAG"
    assert recovered["nodes"][0]["attributes"]["stack"] == ["Milvus", "FastAPI"]


def test_merge_chunk_results_preserves_zero_local_id():
    merged = kg_extraction._merge_chunk_results([
        {
            "nodes": [
                {"local_id": 0, "label": "张三", "type": "PERSON", "attributes": {}},
                {"local_id": 1, "label": "Python", "type": "SKILL", "attributes": {}},
            ],
            "edges": [
                {"source": 0, "target": 1, "relation": "掌握"},
            ],
        }
    ])
    assert len(merged["nodes"]) == 2
    assert len(merged["edges"]) == 1
    assert merged["edges"][0]["relation"] == "掌握"
