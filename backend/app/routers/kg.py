from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.schemas.kg import KGEditRequest
from app.schemas.common import Resp
from app.services import kg_service
from app.dependencies import get_current_user
from app.models.db_models import User

router = APIRouter(tags=["kg"])

def _http_error(exc: ValueError, default_status: int = 404) -> HTTPException:
    text = str(exc)
    if ":" in text:
        code_str, msg = text.split(":", 1)
        if code_str.isdigit():
            code = int(code_str)
            if code_str == "4031":
                status = 403
            elif code_str == "4222":
                status = 422
            elif code_str.startswith("500"):
                status = 500
            elif code_str.startswith("404"):
                status = 404
            else:
                status = default_status
            return HTTPException(status, {"code": code, "msg": msg})
    return HTTPException(default_status, {"code": 4000, "msg": text})


@router.get("/api/v1/kg/{doc_id}")
async def get_kg(doc_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        kg = await kg_service.get_kg(db, doc_id, user.user_id)
    except ValueError as e:
        raise _http_error(e, default_status=404) from e
    return Resp.ok(kg)

@router.patch("/api/v2/kg/{doc_id}")
async def edit_kg(doc_id: str, body: KGEditRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        result = await kg_service.apply_kg_operations(db, doc_id, user.user_id, [op.model_dump() for op in body.operations])
    except ValueError as e:
        code, msg = str(e).split(":", 1)
        status = 403 if code == "4031" else 422 if code == "4222" else 404
        raise HTTPException(status, {"code": int(code), "msg": msg})
    return Resp.ok(result)
