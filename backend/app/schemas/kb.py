from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Optional

class KBCreate(BaseModel):
    name: str = Field(..., max_length=64)
    description: str = ""
    color: str = "blue"
    icon: str = "database"

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("知识库名称不能为空")
        if len(cleaned) > 64:
            raise ValueError("知识库名称长度不能超过64个字符")
        return cleaned

class KBUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None
    icon: Optional[str] = None

class KBOut(BaseModel):
    kb_id: str
    name: str
    description: str
    color: str
    icon: str = "database"
    owner_id: str
    doc_count: int = 0
    indexed_count: int = 0
    total_nodes: int = 0
    total_edges: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
