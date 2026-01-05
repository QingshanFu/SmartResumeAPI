from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import ForeignKey
from datetime import datetime
from typing import Optional, TYPE_CHECKING
import uuid

if TYPE_CHECKING:
    from .accounts import Account


class TaskBase(SQLModel):
    account_id: str = Field(foreign_key="accounts.id", max_length=32)
    task_id: str = Field(unique=True, max_length=128)
    status: str = Field(max_length=20)  # pending, processing, completed, failed
    progress: Optional[int] = Field(default=0)
    resume_id: Optional[str] = Field(default=None, max_length=128)
    result_url: Optional[str] = Field(default=None, max_length=512)
    error_message: Optional[str] = Field(default=None, max_length=2048)
    completed_at: Optional[datetime] = Field(default=None)


class Task(TaskBase, table=True):
    __tablename__ = "tasks"
    id: str = Field(default_factory=lambda: str(uuid.uuid4()).replace("-", "")[:32], primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=datetime.utcnow)