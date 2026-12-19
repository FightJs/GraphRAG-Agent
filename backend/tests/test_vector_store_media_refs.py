import json

from app.services.vector_store import MAX_MEDIA_REFS_CHARS, VectorStore


class _FakeMilvusClient:
    def __init__(self):
        self.inserted = []
        self.deleted = []
        self.search_hits = []

    def has_collection(self, name):
        return True

    def delete(self, collection, filter):
        self.deleted.append((collection, filter))

    def insert(self, collection, rows):
        self.inserted.extend(rows)

    def search(self, *args, **kwargs):
        return [self.search_hits]


def test_upsert_chunks_bounds_media_refs_to_valid_json_and_handles_bad_page_idx(monkeypatch):
    store = VectorStore()
    fake = _FakeMilvusClient()
    monkeypatch.setattr(store, "_connect", lambda: fake)
    monkeypatch.setattr(store, "ensure_collection", lambda dim: None)

    long_refs = [f"img_12345678_{i:04d}" for i in range(250)]
    count = store.upsert_chunks(
        owner_id="user-1",
        doc_id="doc-1",
        chunks=[
            {"chunk_id": 0, "text": "chunk with many refs", "page_idx": "invalid-page", "media_refs": long_refs},
            {"chunk_id": 1, "text": "chunk with bool page", "page_idx": True, "media_refs": "not-a-list"},
        ],
        vectors=[[0.1, 0.2], [0.3, 0.4]],
    )

    assert count == 2
    row0, row1 = fake.inserted
    assert row0["page_idx"] == 0
    assert len(row0["media_refs"]) <= MAX_MEDIA_REFS_CHARS
    parsed0 = json.loads(row0["media_refs"])
    assert isinstance(parsed0, list)
    assert len(parsed0) > 0
    assert len(parsed0) < len(long_refs)
    assert parsed0 == long_refs[: len(parsed0)]

    assert row1["page_idx"] == 0
    assert row1["media_refs"] == "[]"


def test_search_recovers_from_truncated_or_non_list_media_refs(monkeypatch):
    store = VectorStore()
    fake = _FakeMilvusClient()
    fake.search_hits = [
        {
            "entity": {
                "chunk_id": "0",
                "doc_id": "doc-1",
                "text": "truncated json hit",
                "page_idx": 2,
                "media_refs": '["img_12345678_0001", "img_1234',
            },
            "distance": 0.91,
        },
        {
            "entity": {
                "chunk_id": "1",
                "doc_id": "doc-1",
                "text": "non-list json hit",
                "page_idx": 3,
                "media_refs": '{"unexpected": "object"}',
            },
            "distance": 0.85,
        },
    ]
    monkeypatch.setattr(store, "_connect", lambda: fake)

    hits = store.search(query_vector=[0.1, 0.2], owner_id="user-1", doc_ids=["doc-1"], top_k=5)
    assert len(hits) == 2
    assert hits[0]["media_refs"] == []
    assert hits[1]["media_refs"] == []

