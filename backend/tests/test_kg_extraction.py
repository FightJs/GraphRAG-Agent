from app.services import kg_extraction


def test_merge_chunk_results_skips_none_label_and_normalizes_none_type():
    merged = kg_extraction._merge_chunk_results(
        [
            {
                "nodes": [
                    {"local_id": "n1", "label": None, "type": "PERSON"},
                    {"local_id": "n2", "label": "FastAPI", "type": None},
                    {"local_id": "n3", "label": "Python", "type": "SKILL"},
                ],
                "edges": [
                    {"source": "n2", "target": "n3", "relation": None},
                    {"source": None, "target": "n3", "relation": "依赖"},
                    {"source": "n2", "target": "n3", "relation": "基于"},
                ],
            }
        ]
    )
    labels = {n["label"] for n in merged["nodes"]}
    assert "None" not in labels
    assert labels == {"FastAPI", "Python"}

    fastapi = next(n for n in merged["nodes"] if n["label"] == "FastAPI")
    assert fastapi["type"] == "OTHER"

    assert len(merged["edges"]) == 1
    assert merged["edges"][0]["relation"] == "基于"


def test_sanitize_exclusive_types_handles_none_type():
    kept = kg_extraction.sanitize_exclusive_types(
        [
            {"local_id": "n1", "label": "合法", "type": None},
            {"local_id": "n2", "label": "保留类型", "type": "TABLE"},
        ]
    )
    assert len(kept) == 1
    assert kept[0]["label"] == "合法"
