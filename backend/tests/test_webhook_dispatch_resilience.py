import asyncio
import json
import uuid

from app.database import AsyncSessionLocal
from app.models.db_models import Webhook, WebhookDelivery
from app.services import webhook_service


def test_parse_events_json_handles_corrupt_and_non_list():
    assert webhook_service.parse_events_json(None) == []
    assert webhook_service.parse_events_json("") == []
    assert webhook_service.parse_events_json("{broken") == []
    assert webhook_service.parse_events_json('{"event": "index.completed"}') == []
    assert webhook_service.parse_events_json('["index.completed", 123]') == ["index.completed", "123"]


async def test_corrupt_events_json_does_not_break_list_or_dispatch(monkeypatch, client, auth_headers):
    me = await client.get("/api/v2/auth/me", headers=auth_headers)
    owner_id = me.json()["data"]["user_id"]
    corrupt_id = f"corrupt-{uuid.uuid4().hex[:8]}"
    sent_to: list[str] = []

    async def fake_send(url, payload, secret, delivery_id):
        await asyncio.sleep(0.01)
        sent_to.append(url)

    monkeypatch.setattr(webhook_service, "_send", fake_send)

    async with AsyncSessionLocal() as db:
        db.add(
            Webhook(
                webhook_id=corrupt_id,
                owner_id=owner_id,
                url="https://corrupt.example.test/hook",
                events_json="{not-valid-json",
                is_active=True,
            )
        )
        await db.commit()
        healthy = await webhook_service.create_webhook(
            db, owner_id, "https://healthy.example.test/hook", ["index.completed"]
        )

    # list 接口不应因损坏 events_json 返回 500
    resp = await client.get("/api/v2/webhooks", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    by_id = {w["webhook_id"]: w for w in resp.json()["data"]}
    assert by_id[corrupt_id]["events"] == []
    assert by_id[healthy.webhook_id]["events"] == ["index.completed"]

    # dispatch_event 应跳过损坏项并向健康 Webhook 投递，同时跟踪后台任务
    async with AsyncSessionLocal() as db:
        await webhook_service.dispatch_event(db, owner_id, "index.completed", {"doc_id": "d1"})
    pending_snapshot = list(webhook_service._PENDING_TASKS)
    assert len(pending_snapshot) >= 1
    await asyncio.gather(*pending_snapshot)
    assert "https://healthy.example.test/hook" in sent_to
    assert "https://corrupt.example.test/hook" not in sent_to


async def test_deliveries_limit_query_param_and_clamping(client, auth_headers):
    me = await client.get("/api/v2/auth/me", headers=auth_headers)
    owner_id = me.json()["data"]["user_id"]
    async with AsyncSessionLocal() as db:
        wh = await webhook_service.create_webhook(
            db, owner_id, "https://limit.example.test/hook", ["index.completed"]
        )
        for i in range(5):
            db.add(
                WebhookDelivery(
                    delivery_id=str(uuid.uuid4()),
                    webhook_id=wh.webhook_id,
                    event="index.completed",
                    payload_json=json.dumps({"i": i}),
                )
            )
        await db.commit()

    r2 = await client.get(f"/api/v2/webhooks/{wh.webhook_id}/deliveries?limit=2", headers=auth_headers)
    assert r2.status_code == 200, r2.text
    assert len(r2.json()["data"]) == 2

    # limit<=0 被钳制到 1
    r0 = await client.get(f"/api/v2/webhooks/{wh.webhook_id}/deliveries?limit=0", headers=auth_headers)
    assert r0.status_code == 200, r0.text
    assert len(r0.json()["data"]) == 1

    # limit>100 被钳制到 100（正常返回全部 5 条）
    r500 = await client.get(f"/api/v2/webhooks/{wh.webhook_id}/deliveries?limit=500", headers=auth_headers)
    assert r500.status_code == 200, r500.text
    assert len(r500.json()["data"]) == 5
