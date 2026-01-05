from sqlmodel import Field, SQLModel, Relationship
from datetime import datetime
from typing import Optional, TYPE_CHECKING
import uuid

if TYPE_CHECKING:
    from .api_keys import ApiKey


class AccountBase(SQLModel):
    name: str = Field(max_length=255)
    email: str = Field(unique=True, max_length=255)
    plan: str = Field(max_length=50)
    status: str = Field(max_length=20)  # active, suspended, deleted
    quota_daily: Optional[int] = Field(default=100)
    quota_monthly: Optional[int] = Field(default=30000)


class Account(AccountBase, table=True):
    __tablename__ = "accounts"
    id: str = Field(default_factory=lambda: str(uuid.uuid4()).replace("-", "")[:32], primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = Field(default_factory=datetime.utcnow)