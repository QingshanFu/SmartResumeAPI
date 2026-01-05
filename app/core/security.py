from datetime import datetime, timedelta, timezone
from typing import Any
import uuid
import hashlib

import jwt
from fastapi import HTTPException, status, Header, Request
from passlib.context import CryptContext
from sqlmodel import Session

from app.core.config import settings
from app.core.db import engine
from app.crud import get_api_key_by_hash
from app.models.api_keys import ApiKey


def verify_api_key(request: Request, x_api_key: str = Header(...)):
    """
    Verify API key using database lookup
    
    Args:
        request: FastAPI request object to get request state info
        x_api_key: API key obtained from request header
    
    Returns:
        str: Verified API key or raises HTTPException
    
    Raises:
        HTTPException: Raised when API key is invalid or server configuration error occurs
    """
    
    # Generate SHA256 hash of the provided API key
    key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
    
    # Query the database for the API key with the generated hash
    with Session(engine) as session:
        api_key_record = get_api_key_by_hash(session=session, key_hash=key_hash)
        
        # Check if the API key exists and belongs to the configured account
        if not api_key_record or api_key_record.account_id != settings.ACCOUNT_ID:
            # Use the request_id saved in request.state
            request_id = getattr(request.state, 'request_id', f"req_{uuid.uuid4().hex}")
            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            
            # Create the required error response
            error_response = {
                "code": 40101,
                "message": "Authentication failed",
                "error": {
                    "type": "AuthenticationError",
                    "details": "API Key is invalid, expired, or does not exist"
                },
                "requestId": request_id,
                "timestamp": timestamp
            }
            
            # Raise HTTPException, detail is our custom response object
            raise HTTPException(
                status_code=401,
                detail=error_response
            )
    
    return x_api_key
