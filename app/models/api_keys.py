from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import ForeignKey
from datetime import datetime
from typing import Optional, TYPE_CHECKING
import uuid

if TYPE_CHECKING:
    from .accounts import Account


class ApiKeyBase(SQLModel):
    account_id: str = Field(foreign_key="accounts.id", max_length=32)
    key_hash: str = Field(unique=True, max_length=255)  # 存储哈希值
    key_prefix: str = Field(max_length=20)  # sk_live_xxx
    name: Optional[str] = Field(default=None, max_length=255)
    status: str = Field(max_length=20)  # active, revoked
    last_used_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None


class ApiKey(ApiKeyBase, table=True):
    __tablename__ = "api_keys"
    id: str = Field(default_factory=lambda: str(uuid.uuid4()).replace("-", "")[:32], primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=datetime.utcnow)