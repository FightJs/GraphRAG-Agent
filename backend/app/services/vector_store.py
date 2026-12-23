"""Milvus vector store (Lite local file by default) — SPEC-VECTOR.

Collection schema: doc_chunks
  owner_id, doc_id, chunk_id, text, page_idx, media_refs (JSON), vector
"""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

COLLECTION = "doc_chunks"


def _truncate_utf8(text: str, max_bytes: int) -> str:
    """按 UTF-8 字节上限安全截断字符串，避免 Milvus VARCHAR 字节超限或破坏多字节字符。"""
    if max_bytes <= 0 or not text:
        return ""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _safe_page_idx(val) -> int:
    if val is None or isinstance(val, bool):
        return 0
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


def _escape_filter_literal(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


class VectorStore:
    def __init__(self) -> None:
        self._client = None

    def _connect(self):
        if self._client is not None:
            return self._client
        from pymilvus import MilvusClient
        uri = settings.MILVUS_URI
        if uri.startswith("./") or (uri.startswith("/") and not uri.startswith("//")):
            Path(uri).parent.mkdir(parents=True, exist_ok=True)
        self._client = MilvusClient(uri=uri)
        return self._client

    def ensure_collection(self, dim: int) -> None:
        from pymilvus import DataType
        client = self._connect()
        if client.has_collection(COLLECTION):
            return
        schema = client.create_schema(auto_id=False, enable_dynamic_field=True)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=64)
        schema.add_field("owner_id", DataType.VARCHAR, max_length=64)
        schema.add_field("doc_id", DataType.VARCHAR, max_length=64)
        schema.add_field("chunk_id", DataType.VARCHAR, max_length=64)
        schema.add_field("text", DataType.VARCHAR, max_length=4000)
        schema.add_field("page_idx", DataType.INT64)
        schema.add_field("media_refs", DataType.VARCHAR, max_length=2000)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dim)
        index_params = client.prepare_index_params()
        index_params.add_index("vector", index_type="FLAT", metric_type="COSINE")
        client.create_collection(collection_name=COLLECTION, schema=schema, index_params=index_params)
        logger.info("created milvus collection %s dim=%s", COLLECTION, dim)

    def upsert_chunks(
        self,
        *,
        owner_id: str,
        doc_id: str,
        chunks: list[dict],
        vectors: list[list[float]],
    ) -> int:
        if not chunks or not vectors or len(chunks) != len(vectors):
            raise ValueError("chunks/vectors length mismatch")
        dim = len(vectors[0])
        if dim <= 0:
            raise ValueError("embedding dimension must be positive")
        for vec in vectors:
            if len(vec) != dim:
                raise ValueError(f"inconsistent vector dimension: expected {dim}, got {len(vec)}")
        self.ensure_collection(dim)
        client = self._connect()
        rows = []
        for chunk, vec in zip(chunks, vectors):
            raw_cid = chunk.get("id") if chunk.get("id") is not None else chunk.get("chunk_id")
            chunk_id = _truncate_utf8(str(raw_cid if raw_cid is not None else uuid.uuid4()), 64)
            rows.append({
                "id": _truncate_utf8(f"{doc_id}:{chunk_id}", 64),
                "owner_id": _truncate_utf8(str(owner_id), 64),
                "doc_id": _truncate_utf8(str(doc_id), 64),
                "chunk_id": chunk_id,
                "text": _truncate_utf8(chunk.get("text") or "", 3900),
                "page_idx": _safe_page_idx(chunk.get("page_idx")),
                "media_refs": json.dumps(chunk.get("media_refs") or [], ensure_ascii=False)[:1900],
                "vector": vec,
            })
        client.delete(COLLECTION, filter=f'doc_id == "{_escape_filter_literal(doc_id)}"')
        client.insert(COLLECTION, rows)
        return len(rows)

    def search(
        self,
        *,
        query_vector: list[float] | None = None,
        owner_id: str,
        doc_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        if not query_vector or top_k <= 0:
            return []
        client = self._connect()
        if not client.has_collection(COLLECTION):
            return []
        filters = [f'owner_id == "{_escape_filter_literal(owner_id)}"']
        if doc_ids:
            ids = ", ".join(f'"{_escape_filter_literal(d)}"' for d in doc_ids)
            filters.append(f"doc_id in [{ids}]")
        expr = " and ".join(filters)
        output_fields = ["doc_id", "chunk_id", "text", "page_idx", "media_refs"]
        res = client.search(
            COLLECTION,
            data=[query_vector],
            limit=top_k,
            output_fields=output_fields,
            filter=expr,
            search_params={"metric_type": "COSINE"},
        )
        results: list[dict] = []
        for hit in (res[0] if res else []):
            entity = hit.get("entity") or {}
            results.append({
                "chunk_id": entity.get("chunk_id"),
                "doc_id": entity.get("doc_id"),
                "text": entity.get("text") or "",
                "page_idx": entity.get("page_idx") or 0,
                "media_refs": json.loads(entity.get("media_refs") or "[]"),
                "score": hit.get("distance") or hit.get("score") or 0.0,
                "source": "vector",
            })
        return results

    def delete_doc(self, doc_id: str) -> None:
        client = self._connect()
        if client.has_collection(COLLECTION):
            client.delete(COLLECTION, filter=f'doc_id == "{_escape_filter_literal(doc_id)}"')


vector_store = VectorStore()
