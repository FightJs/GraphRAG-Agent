import ast
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.schemas.webhook import WebhookUpdate
from app.services import webhook_service


def test_webhook_update_declares_secret_once_and_no_unused_httpurl():
    schema_path = Path(__file__).resolve().parents[1] / "app" / "schemas" / "webhook.py"
    source = schema_path.read_text(encoding="utf-8")
    assert "HttpUrl" not in source
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "WebhookUpdate")
    secret_defs = [
        stmt for stmt in cls.body if isinstance(stmt, ast.AnnAssign) and getattr(stmt.target, "id", None) == "secret"
    ]
    assert len(secret_defs) == 1
    parsed = WebhookUpdate(url="https://example.com/hook", events=["index.completed"], secret="abc")
    assert parsed.secret == "abc"


def _mock_db():
    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    return db


@pytest.mark.asyncio
async def test_create_webhook_dedupes_events_and_normalizes_empty_secret():
    db = _mock_db()
    wh = await webhook_service.create_webhook(
        db,
        owner_id="user-1",
        url="https://example.com/hook",
        events=["index.completed", "index.failed", "index.completed", "index.failed"],
        secret="",
    )
    assert json.loads(wh.events_json) == ["index.completed", "index.failed"]
    assert wh.secret_plain is None
    assert wh.secret_hash is None


@pytest.mark.asyncio
async def test_update_webhook_dedupes_events_and_clears_secret(monkeypatch):
    db = _mock_db()
    existing = await webhook_service.create_webhook(
        db,
        owner_id="user-1",
        url="https://example.com/hook",
        events=["index.completed"],
        secret="old-secret",
    )
    assert existing.secret_plain == "old-secret"
    assert existing.secret_hash is not None

    monkeypatch.setattr(webhook_service, "get_webhook", AsyncMock(return_value=existing))
    updated = await webhook_service.update_webhook(
        db,
        existing.webhook_id,
        "user-1",
        events=["index.failed", "index.completed", "index.failed"],
        secret="",
    )
    assert json.loads(updated.events_json) == ["index.failed", "index.completed"]
    assert updated.secret_plain is None
    assert updated.secret_hash is None
