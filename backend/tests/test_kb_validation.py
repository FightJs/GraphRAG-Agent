"""Knowledge Base 创建与更新的名称校验及重名冲突回归测试"""
import pytest


class TestKBValidation:
    async def test_create_kb_rejects_blank_name(self, client, auth_headers):
        r = await client.post("/api/v2/kbs", json={"name": "   "}, headers=auth_headers)
        assert r.status_code == 422

    async def test_create_kb_rejects_too_long_name(self, client, auth_headers):
        r = await client.post("/api/v2/kbs", json={"name": "a" * 65}, headers=auth_headers)
        assert r.status_code == 422

    async def test_create_kb_strips_name_whitespace(self, client, auth_headers):
        r = await client.post("/api/v2/kbs", json={"name": "  去除空白测试库  "}, headers=auth_headers)
        assert r.status_code == 201
        assert r.json()["data"]["name"] == "去除空白测试库"

    async def test_update_kb_rejects_blank_name(self, client, auth_headers):
        r0 = await client.post("/api/v2/kbs", json={"name": "空白校验测试库"}, headers=auth_headers)
        assert r0.status_code == 201
        kb_id = r0.json()["data"]["kb_id"]
        r = await client.patch(f"/api/v2/kbs/{kb_id}", json={"name": "  "}, headers=auth_headers)
        assert r.status_code == 422

    async def test_update_kb_duplicate_name_returns_409(self, client, auth_headers):
        r1 = await client.post("/api/v2/kbs", json={"name": "重名校验库A"}, headers=auth_headers)
        assert r1.status_code == 201
        r2 = await client.post("/api/v2/kbs", json={"name": "重名校验库B"}, headers=auth_headers)
        assert r2.status_code == 201
        kb_b_id = r2.json()["data"]["kb_id"]

        r_dup = await client.patch(
            f"/api/v2/kbs/{kb_b_id}", json={"name": "重名校验库A"}, headers=auth_headers
        )
        assert r_dup.status_code == 409
        assert r_dup.json()["detail"]["code"] == 4092

    async def test_update_kb_same_name_on_self_succeeds(self, client, auth_headers):
        r1 = await client.post("/api/v2/kbs", json={"name": "保持原名测试库"}, headers=auth_headers)
        assert r1.status_code == 201
        kb_id = r1.json()["data"]["kb_id"]

        r_same = await client.patch(
            f"/api/v2/kbs/{kb_id}",
            json={"name": "保持原名测试库", "description": "updated"},
            headers=auth_headers,
        )
        assert r_same.status_code == 200
        assert r_same.json()["data"]["description"] == "updated"
