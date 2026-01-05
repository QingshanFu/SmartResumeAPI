import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Callable, List
from logging.handlers import TimedRotatingFileHandler

from app.logging.formatter import TaskFormatter


class EventLogger:
    """Event logger that supports triggering log writes via events"""
    
    def __init__(self, logger_name: str = "resume-worker"):
        self.logger_name = logger_name
        self.logger = logging.getLogger(logger_name)
        self.logger.setLevel(logging.INFO)
        
        # Avoid duplicate handlers
        if not self.logger.handlers:
            # Create log directory
            log_dir = Path("app/log")
            log_dir.mkdir(parents=True, exist_ok=True)
            
            # Create log file path without date suffix (TimedRotatingFileHandler will add it)
            log_filename = f"{self.logger_name}.default.dev.log"
            log_file_path = log_dir / log_filename
            
            # Create timed rotating file handler that rotates at midnight (local time)
            # The suffix will be added automatically in YYYY-MM-DD format
            file_handler = TimedRotatingFileHandler(
                log_file_path,
                when='midnight',      # Rotate at midnight
                interval=1,           # Every 1 day
                backupCount=30,       # Keep 30 days of logs
                encoding='utf-8',
                utc=False,            # Use local time (not UTC)
                atTime=None           # Use default midnight time
            )
            file_handler.suffix = '%Y-%m-%d'  # Set the date format to YYYY-MM-DD
            file_handler.setFormatter(TaskFormatter())
            
            self.logger.addHandler(file_handler)
        
        # Set logger to propagate to ensure all messages are handled properly
        self.logger.propagate = False
        
        # Event listener dictionary
        self._event_listeners: Dict[str, List[Callable]] = {}
    
    def subscribe(self, event_type: str, callback: Callable):
        """Subscribe to an event"""
        if event_type not in self._event_listeners:
            self._event_listeners[event_type] = []
        self._event_listeners[event_type].append(callback)
    
    def unsubscribe(self, event_type: str, callback: Callable):
        """Unsubscribe from an event"""
        if event_type in self._event_listeners:
            if callback in self._event_listeners[event_type]:
                self._event_listeners[event_type].remove(callback)
    
    def emit(self, event_type: str, **kwargs):
        """Emit an event"""
        if event_type in self._event_listeners:
            for callback in self._event_listeners[event_type]:
                try:
                    callback(**kwargs)
                except Exception as e:
                    # Log event handler errors with more context
                    self.logger.error(f"Error in event handler for {event_type}: {str(e)}", extra={
                        'type': 'event_handler_error',
                        'event_type': event_type,
                        'request_id': kwargs.get('request_id', ''),
                        'task_id': kwargs.get('task_id', '')
                    })
    
    def _log_common(self, message: str, log_type: str, level: str, **fields):
        """Common method for logging with standardized format"""
        extra = fields
        extra.update({'type': log_type})
        
        if level == 'info':
            self.logger.info(message, extra=extra)
        elif level == 'error':
            self.logger.error(message, extra=extra)
        elif level == 'warning':
            self.logger.warning(message, extra=extra)
        elif level == 'debug':
            self.logger.debug(message, extra=extra)
        else:
            self.logger.log(getattr(logging, level.upper(), logging.INFO), message, extra=extra)
    
    def log_enqueue(self,
                    request_id: str,
                    payload_size: int,
                    eta: str = "",
                    producer_service: str = "api-gateway",
                    extra: Optional[Dict[str, Any]] = None):
        """Log task enqueue"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'payload_size': payload_size,
            'eta': eta,
            'producer_service': producer_service
        })
        
        self._log_common("Task enqueued", 'task_enqueue', 'info', **extra)
    
    def log_start(self,
                  request_id: str,
                  task_id: str,
                  attempt: int = 1,
                  args: Optional[Dict[str, Any]] = None,
                  kwargs: Optional[Dict[str, Any]] = None,
                  timeout_sec: int = 30,
                  extra: Optional[Dict[str, Any]] = None):
        """Log task start"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'attempt': attempt,
            'task_args': args or {},
            'task_kwargs': kwargs or {},
            'timeout_sec': timeout_sec
        })
        
        self._log_common("Task started", 'task_start', 'info', **extra)
    
    def log_progress(self,
                     request_id: str,
                     task_id: str,
                     step: str,
                     progress_pct: int,
                     detail: str = "",
                     extra: Optional[Dict[str, Any]] = None):
        """Log task progress"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'step': step,
            'progress_pct': progress_pct,
            'detail': detail
        })
        
        self._log_common("Task progress", 'task_progress', 'info', **extra)
    
    def log_success(self,
                    request_id: str,
                    task_id: str,
                    duration_ms: int,
                    result_summary: Optional[Dict[str, Any]] = None,
                    retries: int = 0,
                    extra: Optional[Dict[str, Any]] = None):
        """Log task success"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'duration_ms': duration_ms,
            'result_summary': result_summary or {},
            'retries': retries
        })
        
        self._log_common("Task completed successfully", 'task_success', 'info', **extra)
    
    def log_retry(self,
                  request_id: str,
                  task_id: str,
                  attempt: int,
                  retry_delay_ms: int,
                  reason: str,
                  extra: Optional[Dict[str, Any]] = None):
        """Log task retry"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'attempt': attempt,
            'retry_delay_ms': retry_delay_ms,
            'reason': reason
        })
        
        self._log_common("Task retry", 'task_retry', 'info', **extra)
    
    def log_error(self,
                  request_id: str,
                  task_id: str,
                  duration_ms: int,
                  error_type: str,
                  error_message: str,
                  stack: str = "",
                  retriable: bool = True,
                  extra: Optional[Dict[str, Any]] = None):
        """Log task error"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'duration_ms': duration_ms,
            'error_type': error_type,
            'error_message': error_message,
            'stack': stack,
            'retriable': retriable
        })
        
        self._log_common("Task error", 'task_error', 'error', **extra)
    
    def log_fail(self,
                 request_id: str,
                 task_id: str,
                 duration_ms: int,
                 final_attempt: int,
                 error_type: str,
                 error_message: str,
                 stack: str = "",
                 retriable: bool = False,
                 extra: Optional[Dict[str, Any]] = None):
        """Log task failure"""
        extra = extra or {}
        extra.update({
            'request_id': request_id,
            'task_id': task_id,
            'duration_ms': duration_ms,
            'final_attempt': final_attempt,
            'error_type': error_type,
            'error_message': error_message,
            'stack': stack,
            'retriable': retriable
        })
        
        self._log_common("Task failed", 'task_fail', 'error', **extra)


class TaskLogger(EventLogger):
    """Task logger that inherits from EventLogger"""
    
    def __init__(self, logger_name: str = "resume-worker"):
        super().__init__(logger_name)
        
        # Register default event handlers
        self._register_default_event_handlers()
        
        # Add a fallback handler for any unhandled events
        self.logger.addFilter(self._add_default_type_filter)
    
    def _add_default_type_filter(self, record):
        """Filter to ensure all log records have a type field"""
        if not hasattr(record, 'type') or getattr(record, 'type', 'unknown') == 'unknown':
            # Set a default type if not present
            if not hasattr(record, 'type'):
                setattr(record, 'type', 'unknown')
        return True
    
    def _register_default_event_handlers(self):
        """Register default event handlers"""
        # Task enqueue event
        self.subscribe('task_enqueue', self._handle_task_enqueue)
        
        # Task start event
        self.subscribe('task_start', self._handle_task_start)
        
        # Task progress event
        self.subscribe('task_progress', self._handle_task_progress)
        
        # Task success event
        self.subscribe('task_success', self._handle_task_success)
        
        # Task retry event
        self.subscribe('task_retry', self._handle_task_retry)
        
        # Task error event
        self.subscribe('task_error', self._handle_task_error)
        
        # Task failure event
        self.subscribe('task_fail', self._handle_task_fail)
    
    def _handle_task_event(self, event_type: str, **kwargs):
        """Generic event handler that maps event fields to logging methods"""
        # Get the appropriate log method based on event type
        log_method_map = {
            'task_enqueue': self.log_enqueue,
            'task_start': self.log_start,
            'task_progress': self.log_progress,
            'task_success': self.log_success,
            'task_retry': self.log_retry,
            'task_error': self.log_error,
            'task_fail': self.log_fail,
        }
        
        log_method = log_method_map.get(event_type)
        if log_method:
            # Prepare the arguments for the log method
            log_args = {}
            for key, value in kwargs.items():
                if value is not None:
                    log_args[key] = value
            
            log_method(**log_args)
        else:
            # Log an error if the event type is unknown
            self.logger.error(f"Unknown event type: {event_type}", extra={
                'type': 'unknown_event_type',
                'event_type': event_type,
                'request_id': kwargs.get('request_id', ''),
                'task_id': kwargs.get('task_id', '')
            })
    
    def _handle_task_enqueue(self, **kwargs):
        """Handle task enqueue event"""
        self._handle_task_event('task_enqueue', **kwargs)
    
    def _handle_task_start(self, **kwargs):
        """Handle task start event"""
        self._handle_task_event('task_start', **kwargs)
    
    def _handle_task_progress(self, **kwargs):
        """Handle task progress event"""
        self._handle_task_event('task_progress', **kwargs)
    
    def _handle_task_success(self, **kwargs):
        """Handle task success event"""
        self._handle_task_event('task_success', **kwargs)
    
    def _handle_task_retry(self, **kwargs):
        """Handle task retry event"""
        self._handle_task_event('task_retry', **kwargs)
    
    def _handle_task_error(self, **kwargs):
        """Handle task error event"""
        self._handle_task_event('task_error', **kwargs)
    
    def _handle_task_fail(self, **kwargs):
        """Handle task failure event"""
        self._handle_task_event('task_fail', **kwargs)


# Create global task logger instance
task_logger = TaskLogger()