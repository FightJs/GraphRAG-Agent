"""文档删除时清理向量库中对应向量的回归测试"""
import io
from app.services import document_service


class TestDeleteDocVectorCleanup:
    async def test_delete_doc_invokes_vector_store_delete(self, client, auth_headers, monkeypatch):
        deleted_ids: list[str] = []

        def fake_delete_doc(doc_id: str) -> None:
            deleted_ids.append(doc_id)

        monkeypatch.setattr(document_service.vector_store, "delete_doc", fake_delete_doc)

        resp = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("vec_cleanup.pdf", io.BytesIO(b"%PDF-1.4 vec test"), "application/pdf")},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        doc_id = resp.json()["data"]["doc_id"]

        del_resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert del_resp.status_code == 200
        assert deleted_ids == [doc_id]

    async def test_delete_doc_tolerates_vector_store_error(self, client, auth_headers, monkeypatch):
        def broken_delete_doc(doc_id: str) -> None:
            raise RuntimeError("milvus unavailable")

        monkeypatch.setattr(document_service.vector_store, "delete_doc", broken_delete_doc)

        resp = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("vec_err.pdf", io.BytesIO(b"%PDF-1.4 vec err"), "application/pdf")},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        doc_id = resp.json()["data"]["doc_id"]

        del_resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert del_resp.status_code == 200

        get_resp = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert get_resp.status_code == 404
