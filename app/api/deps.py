from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine

def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session

def verify_api_key_dependency(request: Request, x_api_key: str = Header(...)) -> str:
    """
    API密钥验证依赖函数
    """
    return security.verify_api_key(request, x_api_key)

SessionDep = Annotated[Session, Depends(get_db)]
ApiKeyDep = Annotated[str, Depends(verify_api_key_dependency)]

