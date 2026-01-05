import json
import logging
from datetime import datetime
from typing import Any, Dict


class ApiFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z',
            "level": record.levelname,
            "service": "api",
            "request_id": getattr(record, 'request_id', ''),
            "api_key": getattr(record, 'api_key', ''),
            "endpoint": getattr(record, 'endpoint', ''),
            "method": getattr(record, 'method', ''),
            "status_code": getattr(record, 'status_code', ''),
            "response_time": getattr(record, 'response_time', ''),
            "file_size": getattr(record, 'file_size', 0),
            "request_params": self._safe_serialize(getattr(record, 'request_params', {})),
            "ip_address": getattr(record, 'ip_address', ''),
            "user_agent": getattr(record, 'user_agent', '')
        }
        return json.dumps(log_entry, ensure_ascii=False, default=self._json_serializer)
    
    def _safe_serialize(self, obj: Any) -> Any:
        """Safely serialize object, handling non-JSON serializable types"""
        try:
            # Try direct serialization, return if successful
            json.dumps(obj, ensure_ascii=False, default=self._json_serializer)
            return obj
        except (TypeError, ValueError):
            # If direct serialization fails, use safe serialization method
            return self._make_serializable(obj)
    
    def _make_serializable(self, obj: Any) -> Any:
        """Convert object to JSON serializable format"""
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, (list, tuple)):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, dict):
            return {str(key): self._make_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, set):
            return [self._make_serializable(item) for item in obj]
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        elif hasattr(obj, '__dict__'):
            # For custom objects, extract attributes
            try:
                # Avoid recursion issues
                result = {}
                for key, value in obj.__dict__.items():
                    if not callable(value):
                        result[key] = self._make_serializable(value)
                return result
            except:
                return str(obj)
        else:
            return str(obj)
    
    def _json_serializer(self, obj: Any) -> Any:
        """JSON serializer for special types"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, set):
            return list(obj)
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        else:
            return str(obj)


class TaskFormatter(logging.Formatter):
    def format(self, record):
        # Get basic log information
        log_entry = {
            "timestamp": datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z',
            "level": record.levelname,
            "service": "worker",
            "request_id": getattr(record, 'request_id', ''),
        }
        
        # Add specific fields based on log type
        log_type = getattr(record, 'type', 'unknown')
        if log_type == 'unknown':
            if hasattr(record, 'event_type'):
                log_type = getattr(record, 'event_type', 'unknown')
            log_entry["type"] = log_type
        else:
            log_entry["type"] = log_type
        
        if log_type == "task_enqueue":
            log_entry.update({
                "payload_size": getattr(record, 'payload_size', 0),
                "eta": getattr(record, 'eta', ''),
                "producer_service": getattr(record, 'producer_service', '')
            })
        elif log_type == "task_start":
            log_entry.update({
                "task_id": getattr(record, 'task_id', ''),
                "attempt": getattr(record, 'attempt', 1),
                "args": self._safe_serialize(getattr(record, 'task_args', {})),
                "kwargs": self._safe_serialize(getattr(record, 'task_kwargs', {})),
                "timeout_sec": getattr(record, 'timeout_sec', 30)
            })
        elif log_type == "task_progress":
            log_entry.update({
                "step": getattr(record, 'step', ''),
                "progress_pct": getattr(record, 'progress_pct', 0),
                "detail": getattr(record, 'detail', '')
            })
        elif log_type == "task_success":
            log_entry.update({
                "duration_ms": getattr(record, 'duration_ms', 0),
                "result_summary": self._safe_serialize(getattr(record, 'result_summary', {})),
                "retries": getattr(record, 'retries', 0)
            })
        elif log_type == "task_retry":
            log_entry.update({
                "attempt": getattr(record, 'attempt', 1),
                "retry_delay_ms": getattr(record, 'retry_delay_ms', 0),
                "reason": getattr(record, 'reason', '')
            })
        elif log_type == "task_error":
            log_entry.update({
                "duration_ms": getattr(record, 'duration_ms', 0),
                "error_type": getattr(record, 'error_type', ''),
                "error_message": getattr(record, 'error_message', ''),
                "stack": getattr(record, 'stack', ''),
                "retriable": getattr(record, 'retriable', True)
            })
        elif log_type == "task_fail":
            log_entry.update({
                "duration_ms": getattr(record, 'duration_ms', 0),
                "final_attempt": getattr(record, 'final_attempt', 0),
                "error_type": getattr(record, 'error_type', ''),
                "error_message": getattr(record, 'error_message', ''),
                "stack": getattr(record, 'stack', ''),
                "retriable": getattr(record, 'retriable', False)
            })
        else:
            log_entry.update({
                "task_id": getattr(record, 'task_id', ''),
                "request_id": getattr(record, 'request_id', ''),
                "type": getattr(record, 'type', 'unknown')
            })
        
        return json.dumps(log_entry, ensure_ascii=False, default=self._json_serializer)
    
    def _safe_serialize(self, obj: Any) -> Any:
        """Safely serialize object, handling non-JSON serializable types"""
        try:
            # Try direct serialization, return if successful
            json.dumps(obj, ensure_ascii=False, default=self._json_serializer)
            return obj
        except (TypeError, ValueError):
            # If direct serialization fails, use safe serialization method
            return self._make_serializable(obj)
    
    def _make_serializable(self, obj: Any) -> Any:
        """Convert object to JSON serializable format"""
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, (list, tuple)):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, dict):
            return {str(key): self._make_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, set):
            return [self._make_serializable(item) for item in obj]
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        elif hasattr(obj, '__dict__'):
            # For custom objects, extract attributes
            try:
                # Avoid recursion issues
                result = {}
                for key, value in obj.__dict__.items():
                    if not callable(value):
                        result[key] = self._make_serializable(value)
                return result
            except:
                return str(obj)
        else:
            return str(obj)
    
    def _json_serializer(self, obj: Any) -> Any:
        """JSON serializer for special types"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, set):
            return list(obj)
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        else:
            return str(obj)


class OperationFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z',
            "level": record.levelname,
            "event": getattr(record, 'event', ''),
            "status": getattr(record, 'status', ''),
            "resource": getattr(record, 'resource', ''),
            "resume_id": getattr(record, 'resume_id', ''),
            "task_id": getattr(record, 'task_id', ''),
            "message": getattr(record, 'log_message', '')
        }
        return json.dumps(log_entry, ensure_ascii=False, default=self._json_serializer)
    
    def _safe_serialize(self, obj: Any) -> Any:
        """Safely serialize object, handling non-JSON serializable types"""
        try:
            # Try direct serialization, return if successful
            json.dumps(obj, ensure_ascii=False, default=self._json_serializer)
            return obj
        except (TypeError, ValueError):
            # If direct serialization fails, use safe serialization method
            return self._make_serializable(obj)

    def _make_serializable(self, obj: Any) -> Any:
        """Convert object to JSON serializable format"""
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, (list, tuple)):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, dict):
            return {str(key): self._make_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, set):
            return [self._make_serializable(item) for item in obj]
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        elif hasattr(obj, '__dict__'):
            # For custom objects, extract attributes
            try:
                # Avoid recursion issues
                result = {}
                for key, value in obj.__dict__.items():
                    if not callable(value):
                        result[key] = self._make_serializable(value)
                return result
            except:
                return str(obj)
        else:
            return str(obj)

    def _json_serializer(self, obj: Any) -> Any:
        """JSON serializer for special types"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, set):
            return list(obj)
        elif callable(obj):
            return f"<function {obj.__name__}>" if hasattr(obj, '__name__') else "<function>"
        else:
            return str(obj)