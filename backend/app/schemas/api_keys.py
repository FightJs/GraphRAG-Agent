from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProviderName = Literal["deepseek", "mineru", "embedding"]


class ApiKeyUpsert(BaseModel):
    api_key: str = Field(min_length=8, max_length=4096)

    @field_validator("api_key", mode="before")
    @classmethod
    def strip_api_key(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ProviderStatus(BaseModel):
    provider: ProviderName
    configured: bool
    is_verified: bool
    key_hint: str | None = None
    verified_at: datetime | None = None


class ApiKeyStatusResponse(BaseModel):
    providers: list[ProviderStatus]
    ready: bool
