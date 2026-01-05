from typing import Dict, Any
import asyncio
from datetime import datetime
from sqlmodel import Session
from app.services.resume_service import analyze_resume
from app.core.queue import get_queue_manager
from app.core.config import settings
from app.core.db import engine
from app import crud
from app.logging.logger_task import task_logger


async def process_resume_task(task_data: Dict[str, Any]):
    """
    Process resume analysis task
    """
    request_id = task_data.get('request_id', 'unknown')
    task_id = task_data.get('task_id', 'unknown')
    resume_id = task_data.get('resume_id', 'unknown')
    
    # Log task start
    task_logger.emit('task_start',
                     request_id=request_id,
                     task_id=task_id,
                     attempt=1,
                     args={'resume_id': resume_id})
    
    start_time = datetime.utcnow()
    
    try:
        # Call analyze_resume method from resume_service to process task data
        result = await analyze_resume(task_data)
        
        end_time = datetime.utcnow()
        duration_ms = int((end_time - start_time).total_seconds() * 1000)
                
        # Update task status in database to completed
        with Session(engine) as session:
            # Find the corresponding database task record
            db_task = crud.get_task_by_task_id(session=session, task_id=task_id)
            if db_task:
                # Update task status to completed
                db_task.status = "completed"
                db_task.completed_at = datetime.utcnow()
                db_task.progress = 100
                # If there is a result URL, update it as well
                if 'data' in result and 'resultUrl' in result['data']:
                    db_task.result_url = result['data']['resultUrl']
                
                # Save the updated task record
                crud.update_task(session=session, db_task=db_task, task_in=db_task)
        
        # Log task success
        task_logger.emit('task_success',
                         request_id=request_id,
                         task_id=task_id,
                         duration_ms=duration_ms,
                         result_summary={'status': 'success', 'resume_id': resume_id})
        
        return result
    except Exception as e:
        end_time = datetime.utcnow()
        duration_ms = int((end_time - start_time).total_seconds() * 1000)
        
        # Log task error
        task_logger.emit('task_error',
                         request_id=request_id,
                         task_id=task_id,
                         duration_ms=duration_ms,
                         error_type=type(e).__name__,
                         error_message=str(e))
        
        # Update task status in database to failed
        with Session(engine) as session:
            # Find the corresponding database task record
            db_task = crud.get_task_by_task_id(session=session, task_id=task_id)
            if db_task:
                # Update task status to failed and record error message
                db_task.status = "failed"
                db_task.error_message = str(e)
                db_task.completed_at = datetime.utcnow()
                
                # Save the updated task record
                crud.update_task(session=session, db_task=db_task, task_in=db_task)
        
        # Re-raise the exception to signal failure to the queue system
        raise
        

async def start_worker(queue_name: str = None):
    """
    Start worker process to handle tasks in the queue
    """
    # If no queue name is provided, use the task queue from configuration
    if queue_name is None:
        queue_name = settings.QUEUE_TASKS
    
    queue_manager = get_queue_manager()
    
    try:
        # Ensure queue manager is connected
        await queue_manager.connect()
        
        # Declare queue with priority support during worker startup if it doesn't exist
        await queue_manager.declare_queue(queue_name, max_priority=10)
        
        # Start consuming messages - new interface returns a coroutine function that needs to be called
        consumer_coroutine = queue_manager.consume_messages(queue_name=queue_name, callback_func=process_resume_task)
        consumer_task = asyncio.create_task(consumer_coroutine())
        
        # Wait for the consumer task to complete (which should be indefinite unless there's an error)
        await consumer_task
        
    except KeyboardInterrupt:
        # Disconnect from queue manager before exiting
        try:
            await queue_manager.disconnect()
        except Exception:
            pass
    except Exception as e:
        # Log the exception and disconnect
        try:
            await queue_manager.disconnect()
        except Exception:
            pass
        raise  # Re-raise the exception

if __name__ == "__main__":
    # Start worker when run as script
    asyncio.run(start_worker())