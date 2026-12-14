"""Webhook URL 与事件列表校验回归测试"""


class TestWebhookValidation:
    async def test_create_webhook_rejects_empty_events(self, client, auth_headers):
        r = await client.post(
            "/api/v2/webhooks",
            json={"url": "https://example.com/wh", "events": []},
            headers=auth_headers,
        )
        assert r.status_code == 400
        assert r.json()["detail"]["code"] == 4001

    async def test_create_webhook_rejects_invalid_urls(self, client, auth_headers):
        for bad_url in ("", "   ", "not-a-url", "ftp://example.com/wh", "javascript:alert(1)", "https://"):
            r = await client.post(
                "/api/v2/webhooks",
                json={"url": bad_url, "events": ["index.completed"]},
                headers=auth_headers,
            )
            assert r.status_code == 400, f"expected 400 for url={bad_url!r}, got {r.status_code}"
            assert r.json()["detail"]["code"] == 4001

    async def test_create_webhook_deduplicates_events(self, client, auth_headers):
        r = await client.post(
            "/api/v2/webhooks",
            json={
                "url": "https://example.com/dedup-wh",
                "events": ["index.completed", "index.completed", "index.failed"],
            },
            headers=auth_headers,
        )
        assert r.status_code == 201
        assert r.json()["data"]["events"] == ["index.completed", "index.failed"]

    async def test_update_webhook_rejects_invalid_url_and_empty_events(self, client, auth_headers):
        created = await client.post(
            "/api/v2/webhooks",
            json={"url": "https://example.com/patch-wh", "events": ["index.completed"]},
            headers=auth_headers,
        )
        assert created.status_code == 201
        wh_id = created.json()["data"]["webhook_id"]

        r_bad_url = await client.patch(
            f"/api/v2/webhooks/{wh_id}",
            json={"url": "ftp://invalid.example.com"},
            headers=auth_headers,
        )
        assert r_bad_url.status_code == 400
        assert r_bad_url.json()["detail"]["code"] == 4001

        r_empty_events = await client.patch(
            f"/api/v2/webhooks/{wh_id}",
            json={"events": []},
            headers=auth_headers,
        )
        assert r_empty_events.status_code == 400
        assert r_empty_events.json()["detail"]["code"] == 4001
