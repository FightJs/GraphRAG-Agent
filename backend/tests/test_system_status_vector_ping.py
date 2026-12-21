"""Regression tests for vector_store.ping and /api/v2/system/status reachability check."""
from app.services import vector_store


async def test_system_status_reports_vector_store_ok_when_ping_succeeds(client, auth_headers, monkeypatch):
    called = False

    def ok_ping():
        nonlocal called
        called = True
        return True

    monkeypatch.setattr(vector_store, "ping", ok_ping)
    resp = await client.get("/api/v2/system/status", headers=auth_headers)
    assert resp.status_code == 200
    assert called is True
    assert resp.json()["data"]["vector_store"]["ok"] is True


async def test_system_status_reports_vector_store_down_when_ping_fails(client, auth_headers, monkeypatch):
    def failing_ping():
        raise RuntimeError("milvus unreachable")

    monkeypatch.setattr(vector_store, "ping", failing_ping)
    resp = await client.get("/api/v2/system/status", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["vector_store"]["ok"] is False


def test_vector_store_ping_delegates_to_instance(monkeypatch):
    class FakeClient:
        def __init__(self):
            self.checked = False

        def has_collection(self, name):
            self.checked = True
            return False

    fake_client = FakeClient()
    monkeypatch.setattr(vector_store.vector_store, "_connect", lambda: fake_client)
    assert vector_store.ping() is True
    assert fake_client.checked is True
