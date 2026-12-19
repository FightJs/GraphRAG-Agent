from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.routers import index as index_router
from app.services import index_service


def test_task_dict_handles_corrupt_and_non_list_stages_json():
    now = datetime(2026, 12, 19, 0, 0, 0)
    for raw in (None, "", "{corrupt", '{"stage": "parse"}', "123"):
        task = SimpleNamespace(
            task_id="t1",
            doc_id="d1",
            status="pending",
            progress=0,
            stages_json=raw,
            error_message=None,
            created_at=now,
            updated_at=now,
        )
        assert index_router._task_dict(task)["stages"] == []


@pytest.mark.asyncio
async def test_cancel_index_task_guards_colonless_and_404_value_error(client, auth_headers, monkeypatch):
    monkeypatch.setattr(index_service, "cancel_task", AsyncMock(side_effect=ValueError("bad state")))
    resp = await client.post("/api/v1/index/tasks/t1/cancel", headers=auth_headers)
    assert resp.status_code == 400
    assert resp.json()["detail"] == {"code": 4001, "msg": "bad state"}

    monkeypatch.setattr(index_service, "cancel_task", AsyncMock(side_effect=ValueError("4041:任务不存在")))
    resp_404 = await client.post("/api/v1/index/tasks/t1/cancel", headers=auth_headers)
    assert resp_404.status_code == 404
    assert resp_404.json()["detail"] == {"code": 4041, "msg": "任务不存在"}

    monkeypatch.setattr(index_service, "cancel_task", AsyncMock(side_effect=ValueError("4042:任务不存在")))
    resp_4042 = await client.post("/api/v1/index/tasks/t1/cancel", headers=auth_headers)
    assert resp_4042.status_code == 404
    assert resp_4042.json()["detail"] == {"code": 4042, "msg": "任务不存在"}
