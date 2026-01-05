from typing import Dict, Any
import uuid
from datetime import datetime
from pathlib import Path
from sqlmodel import Session
from app.core.queue import get_queue_manager
from app.core.config import settings
from app import crud
from app.models.tasks import Task
from app.core.db import engine


async def submit_resume_analysis_task(resume_data: Dict[str, Any], task_type: str = "async") -> Dict[str, Any]:
    """
    Submit resume analysis task to queue
    :param resume_data: Data for resume analysis
    :param task_type: Type of task ("sync" for high priority, "async" for low priority)
    """

    # Use passed request_id, generate new one if not provided
    request_id = resume_data.get('request_id', f"req_{uuid.uuid4().hex}")  
    try:
        # Extract file information for validation
        # With the new file_path approach, we don't need to process file_content anymore
        processed_resume_data = resume_data.copy()

        # Generate resume_id and task_id
        resume_id = str(uuid.uuid4())        
        task_id = str(uuid.uuid4())
        
        task_data = {
            **processed_resume_data,
            "resume_id": resume_id,
            "task_id": task_id,
            "request_id": request_id
        }
                
        # Determine priority based on task type
        # Sync tasks have higher priority (8-10), async tasks have lower priority (1-3)
        priority = 9 if task_type.lower() == "sync" else 2
        
        # Send task to queue with priority
        queue_manager = get_queue_manager()
        try:
            await queue_manager.send_message(settings.QUEUE_TASKS, task_data, priority=priority)
        except Exception:
            raise
        
        # Create task record in database
        with Session(engine) as session:
            account_id = settings.ACCOUNT_ID
            
            # Create task object
            task_obj = Task(
                account_id=account_id,
                task_id=task_id,
                status="pending",
                resume_id=resume_id,
                result_url=f"/api/v1/resumes/{resume_id}",
                error_message=None,
                progress=0,
                completed_at=None
            )
            
            # Save task to database
            crud.create_task(session=session, task=task_obj)

        # Return success response indicating task submitted
        response = {
            "code": 202,
            "message": "Accepted",
            "data": {
                "resumeId": resume_id,
                "taskId": task_id,
                "status": "pending",
                "estimatedTime": 10,
                "resultUrl": f"/api/v1/resumes/{resume_id}"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        
        return response
    except Exception as e:
        # Even if there's an error, try to record the failed task to database
        with Session(engine) as session:
            account_id = settings.ACCOUNT_ID
            
            # Create task object
            task_obj = Task(
                account_id=account_id,
                task_id=task_id,
                status="failed",
                resume_id=resume_data.get("resume_id") or str(uuid.uuid4()),
                result_url=None,
                error_message=str(e),
                progress=0,
                completed_at=None
            )
            
            # Save task to database
            crud.create_task(session=session, task=task_obj)
                
        # Return error response
        return {
            "code": 20003,
            "message": f"Error submitting resume analysis task: {str(e)}",
            "data": {
                "resumeId": resume_data.get("resume_id") or "",
                "taskId": task_id,
                "status": "failed",
                "estimatedTime": 0,
                "resultUrl": ""
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }