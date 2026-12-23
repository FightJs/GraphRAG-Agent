from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProviderName = Literal["deepseek", "mineru", "embedding"]


class ApiKeyUpsert(BaseModel):
    api_key: str = Field(min_length=8, max_length=4096)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("API Key 不能包含空白或换行字符")
        if len(cleaned) < 8:
            raise ValueError("API Key 长度不能少于 8 个有效字符")
        return cleaned


class ProviderStatus(BaseModel):
    provider: ProviderName
    configured: bool
    is_verified: bool
    key_hint: str | None = None
    verified_at: datetime | None = None


class ApiKeyStatusResponse(BaseModel):
    providers: list[ProviderStatus]
    ready: bool
