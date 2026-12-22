from fastapi import Depends, HTTPException, status, Cookie
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.config import settings
from app.database import get_db
from app.models.db_models import User
from app.services import key_vault_service

bearer = HTTPBearer(auto_error=False)

def _decode(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail={"code": 4013, "msg": "Token已过期，请刷新"})

def _extract_user_id(payload: dict, code: int) -> str:
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise HTTPException(status_code=401, detail={"code": code, "msg": "无效的认证凭据"})
    return sub.strip()


async def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not cred:
        raise HTTPException(status_code=401, detail={"code": 4010, "msg": "未提供认证信息"})
    payload = _decode(cred.credentials)
    user_id = _extract_user_id(payload, 4010)
    result = await db.execute(select(User).where(User.user_id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail={"code": 4010, "msg": "用户不存在"})
    return user

async def get_refresh_token_user(
    refresh_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not refresh_token:
        raise HTTPException(status_code=401, detail={"code": 4012, "msg": "登录已过期，请重新登录"})
    payload = _decode(refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail={"code": 4012, "msg": "无效的 Refresh Token"})
    user_id = _extract_user_id(payload, 4012)
    result = await db.execute(select(User).where(User.user_id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail={"code": 4012, "msg": "用户不存在"})
    return user


async def require_provider_readiness(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> User:
    missing = await key_vault_service.missing_providers(db, user.user_id)
    if missing:
        raise HTTPException(
            status_code=428,
            detail={"code": 4281, "msg": "请先完成全部 API Key 配置", "missing_providers": missing},
        )
    return user
