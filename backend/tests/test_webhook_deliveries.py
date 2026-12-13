"""Regression tests for GET /api/v2/webhooks/{webhook_id}/deliveries serialization."""
import json
import uuid

from app.database import AsyncSessionLocal
from app.models.db_models import WebhookDelivery


async def test_list_deliveries_exposes_status_and_response_code(client, auth_headers):
    create_resp = await client.post(
        "/api/v2/webhooks",
        json={"url": "https://example.com/deliveries-check", "events": ["index.completed"]},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    wh_id = create_resp.json()["data"]["webhook_id"]

    delivery_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        db.add(
            WebhookDelivery(
                delivery_id=delivery_id,
                webhook_id=wh_id,
                event="index.completed",
                payload_json=json.dumps({"event": "index.completed"}),
                status="delivered",
                response_code=204,
                retry_count=1,
            )
        )
        await db.commit()

    resp = await client.get(f"/api/v2/webhooks/{wh_id}/deliveries", headers=auth_headers)
    assert resp.status_code == 200
    items = resp.json()["data"]
    assert len(items) == 1
    item = items[0]
    assert item["delivery_id"] == delivery_id
    assert item["status"] == "delivered"
    assert item["response_code"] == 204
    assert item["status_code"] == 204
    assert item["retry_count"] == 1
