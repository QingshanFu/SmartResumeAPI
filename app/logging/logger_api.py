import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid
from logging.handlers import TimedRotatingFileHandler

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.datastructures import UploadFile

from app.logging.formatter import ApiFormatter


class APILogger:
    def __init__(self, log_file_path: str = None):
        if log_file_path is None:
            log_dir = Path("app/log")
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file_path = log_dir / "service.access.log"

        self.logger = logging.getLogger('api_logger')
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
            formatter = ApiFormatter()
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def log_request(
        self,
        request_id: str,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_params: Optional[dict] = None,
        file_size: Optional[int] = None,
    ):
        extra = {
            'request_id': request_id,
            'api_key': api_key or '',
            'endpoint': endpoint or '',
            'method': method or '',
            'status_code': '',
            'response_time': '',
            'file_size': file_size or 0,
            'request_params': request_params or {},
            'ip_address': ip_address or '',
            'user_agent': user_agent or ''
        }
        
        self.logger.info("Request received", extra=extra)

    def log_response(
        self,
        request_id: str,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        response_time: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_params: Optional[dict] = None,
        file_size: Optional[int] = None,
    ):
        extra = {
            'request_id': request_id,
            'api_key': api_key or '',
            'endpoint': endpoint or '',
            'method': method or '',
            'status_code': status_code or 0,
            'response_time': response_time or 0,
            'file_size': file_size or 0,
            'request_params': request_params or {},
            'ip_address': ip_address or '',
            'user_agent': user_agent or ''
        }
        
        self.logger.info("Response sent", extra=extra)



api_logger = APILogger()


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = getattr(request.state, 'request_id', f"req_{uuid.uuid4().hex}")
        request.state.request_id = request_id
        
        api_key = request.headers.get("Authorization", "")
        if api_key.startswith("Bearer "):
            api_key = api_key[7:]
        elif not api_key:
            api_key = request.headers.get("X-Api-Key", "")
        
        client_host = request.client.host if request.client else ""
        user_agent = request.headers.get("User-Agent", "")
        method = request.method
        endpoint = request.url.path
        
        start_time = datetime.utcnow()
        
        file_size = 0
        request_params = {}
        
        content_type = request.headers.get("Content-Type", "")
        if "multipart/form-data" in content_type:
            try:
                body_bytes = await request.body()
                file_size = len(body_bytes)
                
                request._body = body_bytes
                form_data = await request.form()
                request_params = {}
                for key, value in form_data.items():
                    if isinstance(value, UploadFile):
                        request_params[key] = f"<file: {value.filename}>"
                    else:
                        request_params[key] = value
            except Exception:
                pass
        elif "application/json" in content_type:
            try:
                body_bytes = await request.body()
                file_size = len(body_bytes)
                
                request._body = body_bytes
                json_data = await request.json()
                request_params = json_data
            except Exception:
                pass
        else:
            request_params = dict(request.query_params)
        
        api_logger.log_request(
            request_id=request_id,
            api_key=api_key,
            endpoint=endpoint,
            method=method,
            ip_address=client_host,
            user_agent=user_agent,
            file_size=file_size,
            request_params=request_params
        )
        
        response = await call_next(request)
        
        end_time = datetime.utcnow()
        response_time = int((end_time - start_time).total_seconds() * 1000)
        
        api_logger.log_response(
            request_id=request_id,
            api_key=api_key,
            endpoint=endpoint,
            method=method,
            status_code=response.status_code,
            response_time=response_time,
            ip_address=client_host,
            user_agent=user_agent,
            file_size=file_size,
            request_params=request_params
        )
        
        return response