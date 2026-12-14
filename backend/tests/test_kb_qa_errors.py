"""POST /api/v2/qa/kb-query 空 doc_ids 与非流式错误事件传播回归测试"""
import json
from app.services import qa_service


class TestKBQueryErrors:
    async def test_kb_query_rejects_empty_doc_ids(self, client, auth_headers):
        for doc_ids in ([], ["   "]):
            r = await client.post(
                "/api/v2/qa/kb-query",
                json={"kb_id": "any-kb", "doc_ids": doc_ids, "question": "测试问题", "stream": False},
                headers=auth_headers,
            )
            assert r.status_code == 400
            assert r.json()["detail"]["code"] == 4007

    async def test_kb_query_non_stream_propagates_sse_error_event(self, client, auth_headers, monkeypatch):
        async def failing_stream(*args, **kwargs):
            yield f"event: error\ndata: {json.dumps({'code': 5002, 'msg': 'LLM调用失败: upstream timeout'}, ensure_ascii=False)}\n\n"

        monkeypatch.setattr(qa_service, "kb_qa_stream", failing_stream)

        r = await client.post(
            "/api/v2/qa/kb-query",
            json={"kb_id": "kb-1", "doc_ids": ["doc-1"], "question": "测试问题", "stream": False},
            headers=auth_headers,
        )
        assert r.status_code == 500
        assert r.json()["detail"]["code"] == 5002
        assert "LLM调用失败" in r.json()["detail"]["msg"]

    async def test_kb_query_non_stream_propagates_404_error_event(self, client, auth_headers, monkeypatch):
        async def not_found_stream(*args, **kwargs):
            yield f"event: error\ndata: {json.dumps({'code': 4043, 'msg': '文档未完成索引'}, ensure_ascii=False)}\n\n"

        monkeypatch.setattr(qa_service, "kb_qa_stream", not_found_stream)

        r = await client.post(
            "/api/v2/qa/kb-query",
            json={"kb_id": "kb-1", "doc_ids": ["doc-1"], "question": "测试问题", "stream": False},
            headers=auth_headers,
        )
        assert r.status_code == 404
        assert r.json()["detail"]["code"] == 4043
