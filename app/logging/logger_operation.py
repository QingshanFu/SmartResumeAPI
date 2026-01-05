import logging
from pathlib import Path
from typing import Optional
from logging.handlers import TimedRotatingFileHandler

from app.logging.formatter import OperationFormatter


class OperationLogger:
    def __init__(self, log_file_path: str = None):
        if log_file_path is None:
            log_dir = Path("app/log")
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file_path = log_dir / "service.operation.log"

        self.logger = logging.getLogger('operation_logger')
        self.logger.setLevel(logging.INFO)

        if not self.logger.handlers:
            handler = TimedRotatingFileHandler(
                log_file_path,
                when='midnight',      # Rotate at midnight
                interval=1,           # Every 1 day
                backupCount=30,       # Keep 30 days of logs
                encoding='utf-8',
                utc=False,            # Use local time (not UTC)
                atTime=None           # Use default midnight time
            )
            handler.suffix = '%Y-%m-%d'  # Set the date format to YYYY-MM-DD
            formatter = OperationFormatter()
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def log_operation(
        self,
        event: str,
        status: str,
        resource: str = "",
        resume_id: str = "",
        task_id: str = "",
        message: str = "",
    ):
        extra = {
            'event': event,
            'status': status,
            'resource': resource,
            'resume_id': resume_id,
            'task_id': task_id,
            'log_message': message
        }
        
        self.logger.info("Operation event", extra=extra)


# Global operation logger instance
operation_logger = OperationLogger()