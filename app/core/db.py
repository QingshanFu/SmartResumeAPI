from sqlmodel import Session, create_engine, select
from sqlmodel import SQLModel
import os

from app import crud
from app.core.config import settings, Settings
from app.models import Account
# Import all models to ensure they are registered in metadata
from app.models import ApiKey, Task
from app.logging.logger_operation import operation_logger

# Base class for SQLModel models
Base = SQLModel

def create_db_engine():
    """Create database engine with logging"""
    engine = create_engine(str(settings.SQLALCHEMY_DATABASE_URI))
    
    operation_logger.log_operation(
        event="create_db_engine_success",
        status="success",
        resource="database_engine",
        message="Database engine created successfully"
    )
    
    return engine


engine = create_db_engine()


# make sure all SQLModel models are imported (app.models) before initializing DB
# otherwise, SQLModel might fail to initialize relationships properly
# for more details: https://github.com/fastapi/full-stack-fastapi-template/issues/28


def init_db(session: Session) -> None:
    # Create all tables based on the models in app/models
    SQLModel.metadata.create_all(engine)
    
    # Check if initial data already exists to avoid duplicates
    existing_account = session.exec(select(Account).where(Account.id == 'f7b4736ad1744bb7af85605fd0e039ed')).first()
    if not existing_account:
        # Create initial account
        from datetime import datetime
        current_time = datetime.utcnow()
        initial_account = Account(
            id='f7b4736ad1744bb7af85605fd0e039ed',
            name='API Platform Service',
            email='',
            plan='free',
            status='active',
            quota_daily=10,
            quota_monthly=30000,
            created_at=current_time,
            updated_at=current_time
        )
        session.add(initial_account)
        session.commit()
        session.refresh(initial_account)
    
    # Check if initial API key already exists to avoid duplicates
    existing_api_key = session.exec(select(ApiKey).where(ApiKey.id == '0123456789abcdef0123456789abcdef')).first()
    if not existing_api_key:
        # Create initial API key
        from datetime import datetime
        current_time = datetime.utcnow()
        initial_api_key = ApiKey(
            id='0123456789abcdef0123456789abcdef',
            account_id='f7b4736ad1744bb7af85605fd0e039ed',
            key_hash='f784a2804ae08ab1bc6c122131f24cbd4775ced18b6b581e01e04d0467e84216',
            key_prefix='sk_',
            name='default',
            status='active',
            last_used_at=None,
            expires_at=None,
            created_at=current_time
        )
        session.add(initial_api_key)
        session.commit()
    
    operation_logger.log_operation(
        event="init_db_success",
        status="success",
        resource="database",
        message="Database initialization completed successfully"
    )
