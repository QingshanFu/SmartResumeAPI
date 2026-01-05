import base64
from typing import Any, List, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import json
from pathlib import Path
from datetime import datetime, timedelta

from app.api.deps import SessionDep, ApiKeyDep
from app.services.resume_service import get_resume_by_id
from app.services.resume_service import analyze_resume_async, analyze_resume_sync
from app.services.resume_service import get_task_by_id, get_resumes_batch, get_jobs_batch
import uuid
from datetime import datetime

router = APIRouter(tags=["resumes"])

class ProcessingOptions(BaseModel):
    page_limit: Optional[int] = 10
    use_force_ocr: Optional[bool] = False
    use_force_json: Optional[bool] = False
    use_pdf_raw_text: Optional[bool] = True
    remove_position_and_company_line: Optional[bool] = False

class ModelOptions(BaseModel):
    max_tokens: Optional[int] = 4096
    temperature: Optional[int] = 0
    top_p: Optional[float] = 1.0
    seed: Optional[int] = 0
    name: Optional[str] = ""
    api_url: Optional[str] = ""
    api_key: Optional[str] = ""

class Options(BaseModel):
    enable_ocr: Optional[bool] = True
    force_rerun: Optional[bool] = False
    timeout: Optional[int] = 100
    processing: Optional[ProcessingOptions] = ProcessingOptions()
    model: Optional[ModelOptions] = ModelOptions()


class BatchResumeRequest(BaseModel):
    resume_ids: List[str]


class BatchJobsRequest(BaseModel):
    job_ids: List[str]


@router.post("/resumes")
async def resumes(
    *,
    session: SessionDep,
    api_key: ApiKeyDep,
    request: Request,
    file: UploadFile = File(...),
    extract_types: Optional[str] = Form(None),
    options_json: Optional[str] = Form(None)
) -> Any:
    """
    Resume analysis interface
    """
    try:
        # Read file content
        content = await file.read()
        
        # Process common resume request logic
        result = await _process_resume_request(content, file.filename, file.content_type or '', extract_types, options_json, request)
        if isinstance(result, JSONResponse):
            return result
        
        resume_data, request_id = result        
        result = await analyze_resume_sync(resume_data)
        
        # Add requestId to return result
        if isinstance(result, dict):
            result["requestId"] = request_id
        return result
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Error analyzing resume: {str(e)}")


@router.post("/resumes/async")
async def resumes_async(
    *,
    session: SessionDep,
    api_key: ApiKeyDep,
    request: Request,
    file: UploadFile = File(...),
    extract_types: Optional[str] = Form(None),  # Pass through form parameter
    options_json: Optional[str] = Form(None)  # Pass options as JSON string
) -> Any:
    """
    Asynchronous resume analysis interface, adds task to queue and returns success response immediately
    """
    try:
        # Read file content
        content = await file.read()
        
        # Process common resume request logic
        result = await _process_resume_request(content, file.filename, file.content_type or '', extract_types, options_json, request)
        if isinstance(result, JSONResponse):
            return result
        
        resume_data, request_id = result        
        result = await analyze_resume_async(resume_data)
        
        # Add requestId to return result
        if isinstance(result, dict):
            result["requestId"] = request_id
        return result
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Error submitting resume analysis task: {str(e)}")


@router.get("/resumes/{resume_id}")
async def get_resume(resume_id: str, api_key: ApiKeyDep, request: Request) -> Any:
   """
   Get resume analysis results by resume ID from cache
   """
   request_id = getattr(request.state, 'request_id', f"req_{uuid.uuid4().hex}")
   request.state.request_id = request_id
   try:
       result = await get_resume_by_id(resume_id, request_id)
       
       # Add requestId to return result
       if isinstance(result, dict):
           result["requestId"] = request_id
       return result
   except Exception as e:       
       error_response = {
           "code": 50001,
           "message": f"Error retrieving resume",
           "error": {
               "type": "ServerError",
               "details": str(e)
           },
           "requestId": request_id,
           "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
       }
       return JSONResponse(status_code=500, content=error_response)


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str, api_key: ApiKeyDep, request: Request) -> Any:
    """
    Query task status by task ID
    """
    request_id = getattr(request.state, 'request_id', f"req_{uuid.uuid4().hex}")
    request.state.request_id = request_id
    try:
        result = await get_task_by_id(job_id, request_id)
        
        # Add requestId to return result
        if isinstance(result, dict):
            result["requestId"] = request_id
        return result
    except Exception as e:
        error_response = {
            "code": 50301,
            "message": f"Error retrieving job",
            "error": {
                "type": "ServerError",
                "details": str(e)
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return JSONResponse(status_code=500, content=error_response)

@router.post("/resumes/batch")
async def get_resumes(request: BatchResumeRequest, api_key: ApiKeyDep, req: Request) -> Any:
     """
     Batch get resume analysis results interface
     """
     request_id = getattr(req.state, 'request_id', f"req_{uuid.uuid4().hex}")
     req.state.request_id = request_id
     resume_ids = request.resume_ids
     if not isinstance(resume_ids, list) or len(resume_ids) > 100:
         error_response = {
             "code": 40001,
             "message": "Invalid parameter format",
             "error": {
                 "type": "ValidationError",
                 "field": "resume_ids",
                 "details": "resume_ids must be an array with at most 100 items"
             },
             "requestId": request_id,
             "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
         }
         return JSONResponse(status_code=400, content=error_response)
     
     result = await get_resumes_batch(resume_ids, request_id)
     
     # Add requestId to return result
     if isinstance(result, dict):
         result["requestId"] = request_id
     return result


@router.post("/jobs/batch")
async def get_jobs(request: BatchJobsRequest, api_key: ApiKeyDep, req: Request) -> Any:
   """
   Batch get job status interface
   """
   request_id = getattr(req.state, 'request_id', f"req_{uuid.uuid4().hex}")
   req.state.request_id = request_id
   job_ids = request.job_ids
   if not isinstance(job_ids, list) or len(job_ids) > 100:
       error_response = {
           "code": 40001,
           "message": "Invalid parameter format",
           "error": {
               "type": "ValidationError",
               "field": "job_ids",
               "details": "job_ids must be an array with at most 100 items"
           },
           "requestId": request_id,
           "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
       }
       return JSONResponse(status_code=400, content=error_response)
   
   result = await get_jobs_batch(job_ids, request_id)
   
   # Add requestId to return result
   if isinstance(result, dict):
       result["requestId"] = request_id
   return result


def _validate_extract_types(extract_types: Optional[List[str]], request_id=None):
   """
   Validate extract_types parameter
   """
       
   # If empty, use default values without error
   if not extract_types:
       return ["basic_info", "work_experience", "education"]
   
   # Check if each type is valid
   valid_types = {"basic_info", "work_experience", "education"}
   invalid_types = []
   
   for extract_type in extract_types:
       if extract_type not in valid_types:
           invalid_types.append(extract_type)
   
   if invalid_types:
       details = f"Invalid extract_types: {invalid_types}. Valid values are: basic_info, work_experience, education"
       error_response = {
           "code": 40001,
           "message": "Invalid parameter format",
           "error": {
               "type": "ValidationError",
               "field": "extract_types",
               "details": details
           },
           "requestId": request_id,
           "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
       }
       return JSONResponse(status_code=400, content=error_response)
   
   # Return deduplicated valid type list
   return list(set(extract_types))


def _validate_options(options_obj: Optional[Options] = None, request_id=None):
    """
    Validate the Options object parameters
    """
        
    def create_error_response(field: str, details: str):
        """Helper function to create standardized error response"""
        return {
            "code": 40001,
            "message": "Invalid parameter format",
            "error": {
                "type": "ValidationError",
                "field": "options",
                "details": details
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
    
    # If no options_obj provided, use default values
    if options_obj is None:
        options_obj = Options()
    
    # Get model and processing options
    model_opts = options_obj.model
    processing_opts = options_obj.processing
    
    # Validate max_tokens must be greater than 0
    if model_opts.max_tokens is not None:
        if not isinstance(model_opts.max_tokens, int) or model_opts.max_tokens <= 0:
            error_response = create_error_response("options", "max_tokens must be an integer greater than 0")
            return JSONResponse(status_code=400, content=error_response)
    
    # Validate temperature must be between 0-2
    if model_opts.temperature is not None:
        if not isinstance(model_opts.temperature, (int, float)) or model_opts.temperature < 0 or model_opts.temperature > 2:
            error_response = create_error_response("options", "temperature must be a number between 0 and 2")
            return JSONResponse(status_code=400, content=error_response)
    
    # Validate top_p must be between 0-1
    if model_opts.top_p is not None:
        if not isinstance(model_opts.top_p, (int, float)) or model_opts.top_p < 0 or model_opts.top_p > 1:
            error_response = create_error_response("options", "top_p must be a number between 0 and 1")
            return JSONResponse(status_code=400, content=error_response)
    
    # Validate page_limit must be an integer (from processing options)
    if processing_opts.page_limit is not None:
        if not isinstance(processing_opts.page_limit, int):
            error_response = create_error_response("options", "page_limit must be an integer")
            return JSONResponse(status_code=400, content=error_response)
    
    # seed can be any integer, no range validation needed (per requirements)
    # Validate seed is an integer (optional, but for completeness)
    if model_opts.seed is not None:
        if not isinstance(model_opts.seed, int):
            error_response = create_error_response("options", "seed must be an integer")
            return JSONResponse(status_code=400, content=error_response)
    
    # If validation passes, return None to indicate success
    return None


def _validate_resume(file_content, file_name, file_content_type, request_id=None):
    """
    Validate resume file and check if it's a PDF
    """
    
    # Check file size - max 10MB
    max_size = 10 * 1024 * 1024  # 10MB in bytes
    if isinstance(file_content, bytes):
        file_size = len(file_content)
    elif isinstance(file_content, str):
        try:
            # Try to decode base64 string to get actual file size
            file_size = len(base64.b64decode(file_content))
        except Exception:
            # If not base64, just get length of string
            file_size = len(file_content.encode('utf-8'))
    else:
        file_size = 0
    
    if file_size > max_size:
        error_response = {
            "code": 20006,
            "message": "Invalid file size",
            "error": {
                "type": "ValidationError",
                "details": "File size should be less than 10M"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return JSONResponse(status_code=200, content=error_response)

    file_ext = Path(file_name).suffix.lower()
    is_allowed = (file_content_type.startswith('application/pdf') or
                 file_ext in ['.pdf'])
                 
    if not is_allowed:
        error_response = {
            "code": 20002,
            "message": "Invalid file format",
            "error": {
                "type": "ValidationError",
                "details": "File must be PDF format"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return JSONResponse(status_code=200, content=error_response)

    # Convert file_content to bytes if it's a string
    if isinstance(file_content, str):
        try:
            file_bytes = base64.b64decode(file_content)
        except Exception:
            file_bytes = file_content.encode('utf-8')
    elif isinstance(file_content, bytes):
        file_bytes = file_content
    else:
        error_response = {
            "code": 20002,
            "message": "Invalid file format",
            "error": {
                "type": "ValidationError",
                "details": "File content type not supported"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return JSONResponse(status_code=200, content=error_response)
    
    # Validate file content using magic bytes
    if len(file_bytes) >= 4 and file_bytes[:4] != b'%PDF':
        error_response = {
            "code": 20002,
            "message": "Invalid file format",
            "error": {
                "type": "ValidationError",
                "details": "File must be PDF format"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return JSONResponse(status_code=200, content=error_response)

    # If file validation passes, return None to indicate success
    return None


def _save_resumefile(file_content: bytes, original_filename: str, content_type: str, request_id: str) -> str:
    """
    Save the resume file and metadata to storage
    Returns the path to the saved file
    """
    # Create directory for this request
    request_dir = Path("storage/resumes") / request_id
    request_dir.mkdir(parents=True, exist_ok=True)
    
    # Save the original file
    original_file_path = request_dir / "original.pdf"
    with open(original_file_path, "wb") as f:
        f.write(file_content)
    
    # Create metadata
    file_size = len(file_content)
    expires_at = datetime.utcnow() + timedelta(days=30)  # Expires in 30 days
    
    metadata = {
        "schema_version": "1.0",
        "request_id": request_id,
        "task_id": None,
        "file": {
            "original_filename": original_filename,
            "stored_path": f"storage/resumes/{request_id}/original.pdf",
            "mime_type": content_type,
            "size_bytes": file_size
        },
        "processing": {
            "status": "uploaded"
        },
        "audit": {
            "created_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at": expires_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        }
    }
    
    # Save metadata
    meta_file_path = request_dir / "meta.json"
    with open(meta_file_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    
    return str(original_file_path)


async def _process_resume_request(content: bytes, filename: str, content_type: str, extract_types: Optional[str], options_json: Optional[str], request: Request):
    """
    Common function to process resume requests for both sync and async endpoints
    """
    request_id = getattr(request.state, 'request_id', f"req_{uuid.uuid4().hex}")
    request.state.request_id = request_id
    
    # Validate file type
    validation_result = _validate_resume(content, filename, content_type or '', request_id)
    if isinstance(validation_result, JSONResponse):
        return validation_result
    
    # Parse options parameter
    options_obj = Options()
    if options_json:
        try:
            options_input = json.loads(options_json)
            if isinstance(options_input, dict):
                processing_data = options_input.get("processing", {})
                model_data = options_input.get("model", {})
                
                options_obj = Options(
                    enable_ocr=options_input.get("enable_ocr", True),
                    force_rerun=options_input.get("force_rerun", False),
                    timeout=options_input.get("timeout", 30),
                    processing=ProcessingOptions(**processing_data) if processing_data else ProcessingOptions(),
                    model=ModelOptions(**model_data) if model_data else ModelOptions()
                )
        except (json.JSONDecodeError, TypeError):
            pass
    
    # Parse and validate extract_types parameter
    extract_types_list = extract_types.split(",") if extract_types else []
    validated_extract_types = _validate_extract_types(extract_types_list, request_id)
    if isinstance(validated_extract_types, JSONResponse):
        return validated_extract_types
    
    # Validate options parameter
    validation_result = _validate_options(options_obj, request_id)
    if isinstance(validation_result, JSONResponse):
        return validation_result
     
    # Build request parameters
    # Save file content to local storage
    file_path = _save_resumefile(content, filename, content_type or '', request_id)
    
    resume_data = {
        "file_path": file_path,
        "file_name": filename,
        "file_content_type": content_type or '',
        "extract_types": validated_extract_types,
        "options_json": {
            "enable_ocr": options_obj.enable_ocr,
            "force_rerun": options_obj.force_rerun,
            "timeout": options_obj.timeout,
            "processing": options_obj.processing.dict(),
            "model": options_obj.model.dict()
        },
        "request_id": request_id
    }
    
    return resume_data, request_id
