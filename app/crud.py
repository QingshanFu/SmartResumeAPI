from typing import Any, Optional
from sqlmodel import Session, select
from datetime import datetime

from app.models import Account, ApiKey, Task


def create_account(*, session: Session, account: Account) -> Account:
    """
    Create an account
    """
    db_obj = Account.model_validate(
        account,
        update={
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_account(*, session: Session, db_account: Account, account_in: Account) -> Account:
    """
    Update account information
    """
    account_data = account_in.model_dump(exclude_unset=True)
    extra_data = {
        "updated_at": datetime.utcnow()
    }
    
    # ID and creation time are not allowed to be updated
    if "id" in account_data:
        del account_data["id"]
    if "created_at" in account_data:
        del account_data["created_at"]
        
    db_account.sqlmodel_update(account_data, update=extra_data)
    session.add(db_account)
    session.commit()
    session.refresh(db_account)
    return db_account


def get_account_by_id(*, session: Session, account_id: str) -> Account | None:
    """
    Get account by ID
    """
    statement = select(Account).where(Account.id == account_id)
    account = session.exec(statement).first()
    return account


def get_account_by_email(*, session: Session, email: str) -> Account | None:
    """
    Get account by email
    """
    statement = select(Account).where(Account.email == email)
    account = session.exec(statement).first()
    return account


def delete_account(*, session: Session, account_id: str) -> bool:
    """
    Delete account
    """
    statement = select(Account).where(Account.id == account_id)
    account = session.exec(statement).first()
    if account:
        session.delete(account)
        session.commit()
        return True
    return False


def create_api_key(*, session: Session, api_key: ApiKey) -> ApiKey:
    """
    Create API key
    """
    db_obj = ApiKey.model_validate(
        api_key,
        update={
            "created_at": datetime.utcnow(),
        }
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def get_api_key_by_id(*, session: Session, api_key_id: str) -> ApiKey | None:
    """
    Get API key by ID
    """
    statement = select(ApiKey).where(ApiKey.id == api_key_id)
    api_key = session.exec(statement).first()
    return api_key


def get_api_key_by_hash(*, session: Session, key_hash: str) -> ApiKey | None:
    """
    Get API key by hash value
    """
    statement = select(ApiKey).where(ApiKey.key_hash == key_hash)
    api_key = session.exec(statement).first()
    return api_key


def update_api_key(*, session: Session, db_api_key: ApiKey, api_key_in: ApiKey) -> ApiKey:
    """
    Update API key information
    """
    api_key_data = api_key_in.model_dump(exclude_unset=True)
    
    # ID and creation time are not allowed to be updated
    if "id" in api_key_data:
        del api_key_data["id"]
    if "created_at" in api_key_data:
        del api_key_data["created_at"]
    
    db_api_key.sqlmodel_update(api_key_data)
    session.add(db_api_key)
    session.commit()
    session.refresh(db_api_key)
    return db_api_key


def delete_api_key(*, session: Session, api_key_id: str) -> bool:
    """
    Delete API key
    """
    statement = select(ApiKey).where(ApiKey.id == api_key_id)
    api_key = session.exec(statement).first()
    if api_key:
        session.delete(api_key)
        session.commit()
        return True
    return False


def create_task(*, session: Session, task: Task) -> Task:
    """
    Create task
    """
    db_obj = Task.model_validate(
        task,
        update={
            "account_id": task.account_id,
            "created_at": datetime.utcnow(),
        }
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def get_task_by_id(*, session: Session, task_id: str) -> Task | None:
    """
    Get task by ID
    """
    statement = select(Task).where(Task.id == task_id)
    task = session.exec(statement).first()
    return task


def get_task_by_task_id(*, session: Session, task_id: str) -> Task | None:
    """
    Get task by task ID
    """
    statement = select(Task).where(Task.task_id == task_id)
    task = session.exec(statement).first()
    return task


def update_task(*, session: Session, db_task: Task, task_in: Task) -> Task:
    """
    Update task information
    """
    task_data = task_in.model_dump(exclude_unset=True)
    
    # ID and creation time are not allowed to be updated
    if "id" in task_data:
        del task_data["id"]
    if "created_at" in task_data:
        del task_data["created_at"]
    
    db_task.sqlmodel_update(task_data)
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task


def delete_task(*, session: Session, task_id: str) -> bool:
    """
    Delete task
    """
    statement = select(Task).where(Task.id == task_id)
    task = session.exec(statement).first()
    if task:
        session.delete(task)
        session.commit()
        return True
    return False


def get_tasks_by_account_id(*, session: Session, account_id: str) -> list[Task]:
    """
    Get task list by account ID
    """
    statement = select(Task).where(Task.account_id == account_id)
    tasks = session.exec(statement).all()
    return tasks
