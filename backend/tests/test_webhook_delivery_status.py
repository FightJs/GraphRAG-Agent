import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.db_models import User, Webhook, WebhookDelivery
from app.services import webhook_service


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def _seed_delivery(factory, delivery_id: str) -> None:
    async with factory() as db:
        user = User(
            user_id="u-1",
            username="whuser",
            email="wh@example.com",
            password_hash="hashed",
        )
        wh = Webhook(
            webhook_id="wh-1",
            owner_id="u-1",
            url="https://example.com/hook",
            events_json='["index.completed"]',
        )
        delivery = WebhookDelivery(
            delivery_id=delivery_id,
            webhook_id="wh-1",
            event="index.completed",
            payload_json='{"event":"index.completed"}',
        )
        db.add_all([user, wh, delivery])
        await db.commit()


@pytest.mark.asyncio
async def test_send_persists_success_status_and_code(monkeypatch):
    engine, factory = await _make_session_factory()
    try:
        await _seed_delivery(factory, "del-200")

        class FakeClient:
            def __init__(self, timeout=10):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                return httpx.Response(200, request=httpx.Request("POST", url))

        monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

        await webhook_service._send(
            "https://example.com/hook",
            {"event": "index.completed"},
            "sec",
            "del-200",
            session_factory=factory,
        )

        async with factory() as db:
            row = (
                await db.execute(
                    select(WebhookDelivery).where(WebhookDelivery.delivery_id == "del-200")
                )
            ).scalar_one()
            assert row.status == "success"
            assert row.response_code == 200
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_send_persists_failed_status_on_500(monkeypatch):
    engine, factory = await _make_session_factory()
    try:
        await _seed_delivery(factory, "del-500")

        class FakeClient:
            def __init__(self, timeout=10):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                return httpx.Response(500, request=httpx.Request("POST", url))

        monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

        await webhook_service._send(
            "https://example.com/hook",
            {"event": "index.completed"},
            None,
            "del-500",
            session_factory=factory,
        )

        async with factory() as db:
            row = (
                await db.execute(
                    select(WebhookDelivery).where(WebhookDelivery.delivery_id == "del-500")
                )
            ).scalar_one()
            assert row.status == "failed"
            assert row.response_code == 500
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_send_persists_failed_status_on_network_error(monkeypatch):
    engine, factory = await _make_session_factory()
    try:
        await _seed_delivery(factory, "del-err")

        class FakeClient:
            def __init__(self, timeout=10):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                raise httpx.ConnectError("connection refused", request=httpx.Request("POST", url))

        monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

        await webhook_service._send(
            "https://example.com/hook",
            {"event": "index.completed"},
            None,
            "del-err",
            session_factory=factory,
        )

        async with factory() as db:
            row = (
                await db.execute(
                    select(WebhookDelivery).where(WebhookDelivery.delivery_id == "del-err")
                )
            ).scalar_one()
            assert row.status == "failed"
            assert row.response_code is None
    finally:
        await engine.dispose()
