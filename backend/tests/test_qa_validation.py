import uuid

import pytest
from pydantic import ValidationError

from app.schemas.qa import KBQARequest, QARequest
from app.services import qa_service


@pytest.mark.parametrize(
    "model,values",
    [
        (QARequest, {"doc_id": "doc-1", "question": "   \t"}),
        (KBQARequest, {"kb_id": "kb-1", "doc_ids": [], "question": "\n "}),
    ],
)
def test_qa_requests_reject_whitespace_question(model, values):
    with pytest.raises(ValidationError):
        model(**values)


def test_qa_requests_trim_question_and_use_independent_options():
    first = QARequest(doc_id="doc-1", question="  hello  ")
    second = QARequest(doc_id="doc-2", question="world")
    first.options.max_tokens = 12

    assert first.question == "hello"
    assert second.options.max_tokens == 1024


@pytest.mark.asyncio
async def test_qa_query_maps_service_not_found_error(client, auth_headers, monkeypatch):
    async def fail(*args, **kwargs):
        raise ValueError("4043:文档未完成索引")

    monkeypatch.setattr(qa_service, "qa_sync", fail)
    response = await client.post(
        "/api/v1/qa/query",
        json={"doc_id": "missing", "question": "查找"},
        headers=auth_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == {"code": 4043, "msg": "文档未完成索引"}


@pytest.mark.asyncio
async def test_qa_query_safely_handles_value_error_without_code_prefix(
    client, auth_headers, monkeypatch
):
    async def fail(*args, **kwargs):
        raise ValueError("缺少可用的 DeepSeek API Key")

    monkeypatch.setattr(qa_service, "qa_sync", fail)
    response = await client.post(
        "/api/v1/qa/query",
        json={"doc_id": "doc-1", "question": "查找"},
        headers=auth_headers,
    )

    assert response.status_code == 400
    assert response.json()["detail"] == {
        "code": 4001,
        "msg": "缺少可用的 DeepSeek API Key",
    }


@pytest.mark.asyncio
async def test_feedback_maps_conflict_error(client, auth_headers, monkeypatch):
    async def fail(*args, **kwargs):
        raise ValueError("4093:该问答已提交过反馈，不可重复")

    monkeypatch.setattr(qa_service, "submit_feedback", fail)
    response = await client.post(
        f"/api/v2/qa/{uuid.uuid4()}/feedback",
        json={"rating": "positive"},
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == 4093
