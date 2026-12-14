import json
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.schemas.webhook import WebhookCreate, WebhookUpdate
from app.schemas.common import Resp
from app.services import webhook_service
from app.dependencies import get_current_user
from app.models.db_models import User

router = APIRouter(prefix="/api/v2/webhooks", tags=["webhooks"])

VALID_EVENTS = {"index.completed", "index.failed"}


def _validate_webhook_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(c.isspace() for c in cleaned):
        raise HTTPException(400, {"code": 4001, "msg": "Webhook URL 需为有效的 http(s) 地址"})
    return cleaned


def _validate_webhook_events(events: list[str]) -> list[str]:
    unique_events = list(dict.fromkeys(events))
    if not unique_events:
        raise HTTPException(400, {"code": 4001, "msg": "请至少选择一个触发事件"})
    for e in unique_events:
        if e not in VALID_EVENTS:
            raise HTTPException(400, {"code": 4001, "msg": f"不支持的事件类型: {e}"})
    return unique_events


@router.post("", status_code=201)
async def create_webhook(body: WebhookCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    url = _validate_webhook_url(body.url)
    events = _validate_webhook_events(body.events)
    wh = await webhook_service.create_webhook(db, user.user_id, url, events, body.secret)
    return Resp.ok(_wh_dict(wh))

@router.get("")
async def list_webhooks(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    whs = await webhook_service.list_webhooks(db, user.user_id)
    return Resp.ok([_wh_dict(w) for w in whs])

@router.get("/{webhook_id}")
async def get_webhook(webhook_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        wh = await webhook_service.get_webhook(db, webhook_id, user.user_id)
    except ValueError as e:
        raise HTTPException(404, {"code": 4044, "msg": str(e).split(":", 1)[-1]})
    return Resp.ok(_wh_dict(wh))

@router.delete("/{webhook_id}")
async def delete_webhook(webhook_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        await webhook_service.delete_webhook(db, webhook_id, user.user_id)
    except ValueError as e:
        raise HTTPException(404, {"code": 4044, "msg": str(e).split(":", 1)[-1]})
    return Resp.ok(msg="Webhook已删除")

@router.patch("/{webhook_id}")
async def update_webhook(webhook_id: str, body: WebhookUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    url = _validate_webhook_url(body.url) if body.url is not None else None
    events = _validate_webhook_events(body.events) if body.events is not None else None
    try:
        wh = await webhook_service.update_webhook(
            db, webhook_id, user.user_id,
            url=url, events=events, secret=body.secret, is_active=body.is_active,
        )
    except ValueError as e:
        raise HTTPException(404, {"code": 4044, "msg": str(e).split(":", 1)[-1]})
    return Resp.ok(_wh_dict(wh))

@router.get("/{webhook_id}/deliveries")
async def list_deliveries(webhook_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        deliveries = await webhook_service.list_deliveries(db, webhook_id, user.user_id)
    except ValueError as e:
        raise HTTPException(404, {"code": 4044, "msg": str(e).split(":", 1)[-1]})
    return Resp.ok([_delivery_dict(d) for d in deliveries])

def _delivery_dict(d) -> dict:
    return {
        "delivery_id": d.delivery_id, "webhook_id": d.webhook_id, "event": d.event,
        "status_code": getattr(d, "status_code", None),
        "payload_json": getattr(d, "payload_json", None),
        "created_at": d.created_at.isoformat() + "Z",
    }

def _wh_dict(wh) -> dict:
    return {
        "webhook_id": wh.webhook_id, "url": wh.url,
        "events": json.loads(wh.events_json), "is_active": wh.is_active,
        "created_at": wh.created_at.isoformat() + "Z",
    }
