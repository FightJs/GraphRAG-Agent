"""vector_store UTF-8 字节截断、page_idx 容错、向量维度与 search 边界测试。"""
import pytest

from app.services.vector_store import VectorStore, _truncate_utf8


class _FakeMilvusClient:
    def __init__(self):
        self.deleted_filters = []
        self.inserted_rows = []
        self.search_calls = []

    def has_collection(self, name: str) -> bool:
        return True

    def delete(self, collection: str, filter: str):
        self.deleted_filters.append(filter)

    def insert(self, collection: str, rows: list[dict]):
        self.inserted_rows.extend(rows)

    def search(self, collection: str, data, limit: int, output_fields, filter: str, search_params):
        self.search_calls.append({"limit": limit, "filter": filter})
        return [[{"entity": {"chunk_id": "0", "doc_id": "d1", "text": "ok", "page_idx": 0, "media_refs": "[]"}, "distance": 0.9}]]


def test_truncate_utf8_respects_byte_limit_without_corrupting_multibyte():
    chinese = "中" * 2000  # 2000 字符 = 6000 UTF-8 字节
    out = _truncate_utf8(chinese, 3900)
    assert len(out.encode("utf-8")) <= 3900
    assert len(out) == 1300
    # 含 4 字节 emoji 的边界切分不报错
    mixed = "a" + "🚀" * 10
    clipped = _truncate_utf8(mixed, 7)
    assert len(clipped.encode("utf-8")) <= 7
    assert clipped == "a🚀"


def test_upsert_chunks_utf8_truncation_and_page_idx_coercion():
    store = VectorStore()
    fake = _FakeMilvusClient()
    store._client = fake

    long_cn = "数" * 2000
    count = store.upsert_chunks(
        owner_id="u1",
        doc_id='doc"1',
        chunks=[
            {"chunk_index": 0, "id": "0", "text": long_cn, "page_idx": "cover"},
            {"chunk_index": 1, "id": "1", "text": "ok", "page_idx": True},
        ],
        vectors=[[0.1, 0.2], [0.3, 0.4]],
    )
    assert count == 2
    assert len(fake.inserted_rows[0]["text"].encode("utf-8")) <= 3900
    assert fake.inserted_rows[0]["page_idx"] == 0
    assert fake.inserted_rows[1]["page_idx"] == 0
    assert len(fake.inserted_rows[0]["id"].encode("utf-8")) <= 64
    assert fake.deleted_filters[0] == 'doc_id == "doc\\"1"'


def test_upsert_chunks_rejects_zero_or_mismatched_vector_dimensions():
    store = VectorStore()
    store._client = _FakeMilvusClient()

    with pytest.raises(ValueError, match="positive"):
        store.upsert_chunks(owner_id="u1", doc_id="d1", chunks=[{"text": "a"}], vectors=[[]])

    with pytest.raises(ValueError, match="inconsistent"):
        store.upsert_chunks(
            owner_id="u1",
            doc_id="d1",
            chunks=[{"text": "a"}, {"text": "b"}],
            vectors=[[0.1, 0.2], [0.1, 0.2, 0.3]],
        )


def test_search_non_positive_top_k_and_delete_doc_escaping():
    store = VectorStore()
    fake = _FakeMilvusClient()
    store._client = fake

    assert store.search(query_vector=[0.1, 0.2], owner_id="u1", top_k=0) == []
    assert store.search(query_vector=[0.1, 0.2], owner_id="u1", top_k=-3) == []
    assert fake.search_calls == []

    hits = store.search(query_vector=[0.1, 0.2], owner_id='u"1', doc_ids=['d\\1'], top_k=2)
    assert len(hits) == 1
    assert fake.search_calls[0]["filter"] == 'owner_id == "u\\"1" and doc_id in ["d\\\\1"]'

    store.delete_doc('bad"doc')
    assert fake.deleted_filters[-1] == 'doc_id == "bad\\"doc"'
