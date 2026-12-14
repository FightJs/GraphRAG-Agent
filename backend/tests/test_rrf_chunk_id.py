"""vector_store 与 _rrf_fuse 的 chunk_id 对齐及 chunk_index=0 回归测试"""
import asyncio
from types import SimpleNamespace

from app.services import qa_service
from app.services.vector_store import VectorStore


class _FakeMilvusClient:
    def __init__(self):
        self.deleted_filters: list[str] = []
        self.inserted_rows: list[dict] = []

    def has_collection(self, name: str) -> bool:
        return True

    def delete(self, name: str, filter: str) -> None:
        self.deleted_filters.append(filter)

    def insert(self, name: str, rows: list[dict]) -> None:
        self.inserted_rows.extend(rows)


def test_upsert_chunks_preserves_zero_chunk_index():
    store = VectorStore()
    fake_client = _FakeMilvusClient()
    store._client = fake_client

    chunks = [
        {"text": "first chunk", "page_idx": 0, "chunk_index": 0, "media_refs": []},
        {"text": "second chunk", "page_idx": 1, "chunk_index": 1, "media_refs": []},
    ]
    vectors = [[0.1, 0.2], [0.3, 0.4]]
    count = store.upsert_chunks(owner_id="u1", doc_id="doc1", chunks=chunks, vectors=vectors)

    assert count == 2
    assert [row["chunk_id"] for row in fake_client.inserted_rows] == ["0", "1"]
    assert [row["id"] for row in fake_client.inserted_rows] == ["doc1:0", "doc1:1"]


def test_rrf_fuse_preserves_zero_chunk_id():
    vec_hits = [
        {"chunk_id": "0", "text": "alpha", "source": "vector"},
        {"chunk_id": "1", "text": "beta", "source": "vector"},
    ]
    kw_hits = [
        {"chunk_id": 0, "text": "alpha-different-snippet", "source": "keyword"},
    ]
    fused = qa_service._rrf_fuse([vec_hits, kw_hits], k=60)
    assert len(fused) == 2
    assert str(fused[0]["chunk_id"]) == "0"
    assert fused[0]["source"] == "rrf:keyword+vector"


def test_agentic_retrieve_fuses_vector_and_keyword_on_chunk_index_zero(monkeypatch):
    sample_chunks = [
        {"text": "GraphRAG 系统采用 RRF 融合检索", "page_idx": 0, "chunk_index": 0, "media_refs": []},
        {"text": "其他无关段落内容", "page_idx": 1, "chunk_index": 1, "media_refs": []},
    ]
    monkeypatch.setattr(qa_service, "_load_chunks", lambda doc_id: sample_chunks)
    monkeypatch.setattr(qa_service.settings, "MOCK_EXTERNAL_SERVICES", False)

    async def fake_get_secret(db, user_id, provider):
        return "fake-key"

    async def fake_embed_query(api_key, text):
        return [0.1, 0.2]

    def fake_search(*, query_vector, owner_id, doc_ids=None, top_k=5):
        return [
            {
                "chunk_id": "0",
                "doc_id": "d1",
                "text": "GraphRAG 系统采用 RRF 融合检索",
                "page_idx": 0,
                "media_refs": [],
                "score": 0.95,
                "source": "vector",
            }
        ]

    monkeypatch.setattr(qa_service.key_vault_service, "get_verified_secret_or_none", fake_get_secret)
    monkeypatch.setattr(qa_service.embedding_service, "embed_query", fake_embed_query)
    monkeypatch.setattr(qa_service.vector_store, "search", fake_search)

    _ctx, sources, _sub_qs = asyncio.run(
        qa_service._agentic_retrieve(
            user_id="u1",
            question="RRF 融合检索",
            doc_id="d1",
            doc_title="doc.pdf",
            kg={"nodes": [], "edges": []},
            db=SimpleNamespace(),
        )
    )
    assert len(sources) == 1
    assert sources[0]["chunk_id"] == "0"
