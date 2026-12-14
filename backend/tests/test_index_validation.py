"""索引启动与批量索引请求校验回归测试"""
import io


class TestIndexValidation:
    async def test_start_index_missing_doc_returns_404(self, client, auth_headers):
        r = await client.post("/api/v1/documents/nonexistent-doc-id/index", headers=auth_headers)
        assert r.status_code == 404
        assert r.json()["detail"]["code"] == 4041

    async def test_batch_index_rejects_non_list_doc_ids_with_422(self, client, auth_headers):
        for payload in ({"doc_ids": 123}, {"doc_ids": "abc"}, {"doc_ids": None}, {}):
            r = await client.post("/api/v2/index/batch", json=payload, headers=auth_headers)
            assert r.status_code == 422

    async def test_batch_index_rejects_empty_and_too_many_doc_ids(self, client, auth_headers):
        r_empty = await client.post("/api/v2/index/batch", json={"doc_ids": []}, headers=auth_headers)
        assert r_empty.status_code == 400
        assert r_empty.json()["detail"]["code"] == 4007

        r_blank = await client.post("/api/v2/index/batch", json={"doc_ids": ["   "]}, headers=auth_headers)
        assert r_blank.status_code == 400
        assert r_blank.json()["detail"]["code"] == 4007

        r_too_many = await client.post(
            "/api/v2/index/batch", json={"doc_ids": [f"d{i}" for i in range(11)]}, headers=auth_headers
        )
        assert r_too_many.status_code == 400
        assert r_too_many.json()["detail"]["code"] == 4007

    async def test_batch_index_deduplicates_doc_ids(self, client, auth_headers):
        up = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("dedup_batch.pdf", io.BytesIO(b"%PDF-1.4 dedup"), "application/pdf")},
            headers=auth_headers,
        )
        assert up.status_code == 201
        doc_id = up.json()["data"]["doc_id"]

        r = await client.post(
            "/api/v2/index/batch", json={"doc_ids": [doc_id, doc_id]}, headers=auth_headers
        )
        assert r.status_code == 202
        data = r.json()["data"]
        assert len(data["tasks"]) == 1
        assert data["skipped"] == []
