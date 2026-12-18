import pytest
from pydantic import ValidationError

from app.schemas.qa import FeedbackRequest, QAOptions
from app.services import qa_service


async def test_feedback_endpoint_rejects_invalid_rating(client, auth_headers):
    for bad_rating in ("meh", "", "neutral"):
        resp = await client.post(
            "/api/v2/qa/nonexistent-query/feedback",
            json={"rating": bad_rating},
            headers=auth_headers,
        )
        assert resp.status_code == 422


def test_feedback_request_accepts_valid_ratings():
    assert FeedbackRequest(rating="positive").rating == "positive"
    assert FeedbackRequest(rating="negative", comment="ok").rating == "negative"


async def test_submit_feedback_service_rejects_invalid_rating():
    with pytest.raises(ValueError, match=r"^4001:"):
        await qa_service.submit_feedback(None, "q-1", "u-1", "invalid")  # type: ignore[arg-type]


def test_qa_options_bounds():
    ok_min = QAOptions(max_tokens=1, temperature=0.0)
    assert ok_min.max_tokens == 1
    assert ok_min.temperature == 0.0

    ok_max = QAOptions(max_tokens=32768, temperature=2.0)
    assert ok_max.max_tokens == 32768
    assert ok_max.temperature == 2.0

    for bad_kwargs in (
        {"max_tokens": 0},
        {"max_tokens": -5},
        {"max_tokens": 99999},
        {"temperature": -0.1},
        {"temperature": 2.5},
    ):
        with pytest.raises(ValidationError):
            QAOptions(**bad_kwargs)
