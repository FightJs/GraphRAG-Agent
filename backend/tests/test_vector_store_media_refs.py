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
