import asyncio
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any
from concurrent.futures import ThreadPoolExecutor

from smartresume import ResumeAnalyzer
from smartresume.utils.config import config
from sqlmodel import Session

from app import crud
from app.services.task_service import submit_resume_analysis_task
from app.core.cache import get_cached_result, set_cached_result
from app.core.config import settings
from app.core.db import engine


async def analyze_resume(resume_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze resume data and return analysis results
    """
    start_time = time.time()
    task_id = resume_data.get('task_id')
    resume_id = resume_data.get('resume_id')
    request_id = resume_data.get('request_id', f"req_{uuid.uuid4().hex}")  
    if not resume_id:
        raise ValueError("resume_id is required and must be provided in resume_data")
    
    try:
        file_path = resume_data.get('file_path')
        file_name = resume_data.get('file_name')
        extract_types = resume_data.get('extract_types', ["basic_info", "work_experience", "education"])
        options_json = resume_data.get('options_json', {})
        
        if not file_path:
            raise ValueError("file_path is required")
        
        if not file_name:
            raise ValueError("file_name is required")
        
        force_rerun = options_json.get('force_rerun', False)
        # Waiting for adding logic to handle this
        
        # Check if the file exists
        if not os.path.exists(file_path):
            raise ValueError(f"File does not exist at path: {file_path}")        

        # Force to using direct model in SmartResume
        config.use_direct_models = True
        config.direct_model_name = "models/Qwen3-0.6B"        
        config.model_download = {
            "source": "modelscope",
            "models_dir": {
                "llm": "models",
                "layout": "models"
            },
            "auto_download": True
        }

        init_ocr = options_json.get('init_ocr', False)
        init_llm = options_json.get('init_llm', True)
                
        analyzer = ResumeAnalyzer(init_ocr=init_ocr, init_llm=init_llm)
        analyzer.update_config(page_limit=options_json.get('processing', {}).get('page_limit'),
                               use_force_ocr=options_json.get('processing', {}).get('use_force_ocr'),
                               use_force_json=options_json.get('processing', {}).get('use_force_json'),
                               use_pdf_raw_text=options_json.get('processing', {}).get('use_pdf_raw_text'),
                               remove_position_and_company_line=options_json.get('processing', {}).get('remove_position_and_company_line'),
                               max_tokens=options_json.get('model', {}).get('max_tokens'),
                               temperature=options_json.get('model', {}).get('temperature'),
                               top_p=options_json.get('model', {}).get('top_p'),
                               seed=options_json.get('model', {}).get('seed'),
                               name=options_json.get('model', {}).get('name'),
                               api_url=options_json.get('model', {}).get('api_url'),
                               api_key=options_json.get('model', {}).get('api_key'))
        
        pipeline_kwargs = {
            'cv_path': file_path,
            'resume_id': resume_id,
            'extract_types': extract_types
        }
        
        # Run the long-running task in a separate thread to avoid blocking the queue heartbeat
        result = await asyncio.to_thread(analyzer.pipeline, **pipeline_kwargs)
        
        processing_time = time.time() - start_time
        
        pages_count = 1
        if isinstance(result, dict) and 'pages' in result:
            pages_count = len(result.get('pages', []))
        elif isinstance(result, dict) and 'data' in result and isinstance(result['data'], list):
            pages_count = len(result.get('data'))
        elif isinstance(result, list):
            pages_count = len(result)
        
        response = {
            "code": 200,
            "message": "success",
            "data": {
                "jobId": task_id,
                "resumeId": resume_id,
                "result": {
                    "basicInfo": result.get('basicInfo', {}),
                    "workExperience": result.get('workExperience', {}),
                    "education": result.get('education', {})
                }
            },
           "metadata": {
                "processingTime": round(processing_time, 2),
                "pagesCount": pages_count,
                "textLength": os.path.getsize(file_path) if file_path and os.path.exists(file_path) else 0
           },
           "requestId": request_id,
           "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }

        set_cached_result(resume_id, response)
        
        return response
    except Exception as e:
        processing_time = time.time() - start_time
        response = {
            "code": 20003,
            "message": f"Error analyzing resume: {str(e)}",
            "data": {
                "jobId": task_id,
                "resumeId": resume_id,
                "result": {}
            },
            "metadata": {
                "processingTime": round(processing_time, 2),
                "pagesCount": 0,
                "textLength": 0
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }

        set_cached_result(resume_id, response)
        
        return response
    finally:
        pass


async def get_resume_by_id(resume_id: str, request_id: str = None) -> Dict[str, Any]:
    """
    Get resume analysis results by resume ID from cache
    """
    if request_id is None:
        request_id = f"req_{uuid.uuid4().hex}"
    
    cached_result = get_cached_result(resume_id)
    
    if cached_result:
        return cached_result
    else:
        error_response = {
            "code": 20005,
            "message": "Resume not found",
            "error": {
                "type": "NotFoundError",
                "details": "The requested resume does not exist"
            },
            "requestId": request_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        return error_response


async def analyze_resume_async(resume_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Asynchronously analyze resume data, submit task to QUEUE_ASYNC_TASKS queue and return success response immediately
    """
    return await submit_resume_analysis_task(resume_data, 'async')


async def analyze_resume_sync(resume_data: Dict[str, Any], timeout: int = 60) -> Dict[str, Any]:
    """
    Synchronously analyze resume data, put task in QUEUE_SYNC_TASKS queue to wait for processing,
    wait for processing to complete before returning
    Process each extract_type separately and merge results
    """
    request_id = resume_data.get('request_id', f"req_{uuid.uuid4().hex}")
    options_json = resume_data.get('options_json', {})
    timeout = options_json.get('timeout', timeout)
    
    extract_types = resume_data.get('extract_types')
    
    # Process each extract_type separately and merge results
    start_time = time.time()
    merged_result = {}
    max_processing_time = 0
    final_resume_id = ""
    
    # Submit all tasks first to queue, then wait for results
    task_info_list = []
    
    # Submit tasks for all extract_types
    for extract_type in extract_types:
        single_resume_data = resume_data.copy()
        single_resume_data['extract_types'] = [extract_type]
        
        # Submit task for single extract_type
        task_submission_result = await submit_resume_analysis_task(single_resume_data, 'sync')
        
        if task_submission_result["code"] != 202:
            return task_submission_result
        
        resume_id = task_submission_result["data"]["resumeId"]
        final_resume_id = resume_id
        task_info_list.append({
            'extract_type': extract_type,
            'resume_id': resume_id,
            'task_start_time': time.time()
        })
    
    # Wait for all tasks to complete in a separate loop
    for task_info in task_info_list:
        extract_type = task_info['extract_type']
        resume_id = task_info['resume_id']
        task_start_time = task_info['task_start_time']
        
        # Create a separate asyncio task for monitoring with timeout
        try:
            while time.time() - task_start_time < timeout:
                cached_result = get_cached_result(resume_id)
                if cached_result and cached_result.get("code") == 200:
                    # Update max processing time
                    task_processing_time = time.time() - task_start_time
                    if task_processing_time > max_processing_time:
                        max_processing_time = task_processing_time
                    
                    # Extract result for this extract_type
                    result_data = cached_result.get("data", {}).get("result", {})
                    
                    # Map extract_type to the corresponding result field
                    if extract_type == "basic_info":
                        merged_result["basicInfo"] = result_data.get("basicInfo", {})
                    elif extract_type == "work_experience":
                        merged_result["workExperience"] = result_data.get("workExperience", {})
                    elif extract_type == "education":
                        merged_result["education"] = result_data.get("education", {})
                    else:
                        # Handle other extract types generically
                        # Convert snake_case to camelCase for consistency
                        camel_case_key = ''.join(word.capitalize() if i > 0 else word for i, word in enumerate(extract_type.split('_')))
                        if camel_case_key[0].isupper():
                            camel_case_key = camel_case_key[0].lower() + camel_case_key[1:]
                        else:
                            camel_case_key = camel_case_key.lower()
                        merged_result[camel_case_key] = result_data.get(camel_case_key, {})
                    
                    break
                
                # Add a small delay to prevent busy waiting and reduce load on Redis
                await asyncio.sleep(0.5)
            else:
                # Timeout for this specific task
                return {
                    "code": 50004,
                    "message": "Request Timeout",
                    "data": {
                        "jobId": "",
                        "resumeId": resume_id,
                        "status": "timeout",
                        "result": {}
                    },
                    "metadata": {
                        "processingTime": round(timeout, 2),
                        "pagesCount": 0,
                        "textLength": os.path.getsize(resume_data.get('file_path', '')) if resume_data.get('file_path', '') and os.path.exists(resume_data.get('file_path', '')) else 0
                    },
                    "requestId": request_id,
                    "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
                }
        except asyncio.CancelledError:
            # Handle cancellation gracefully to avoid leaving resources open
            return {
                "code": 50004,
                "message": "Request Timeout",
                "data": {
                    "jobId": "",
                    "resumeId": resume_id,
                    "status": "timeout",
                    "result": {}
                },
                "metadata": {
                    "processingTime": round(time.time() - task_start_time, 2),
                    "pagesCount": 0,
                    "textLength": os.path.getsize(resume_data.get('file_path', '')) if resume_data.get('file_path', '') and os.path.exists(resume_data.get('file_path', '')) else 0
                },
                "requestId": request_id,
                "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
            }    

    # Get pages_count from cached_result if available
    pages_count = 1
    # Look for pages_count in any of the cached results
    for task_info in task_info_list:
        resume_id = task_info['resume_id']
        cached_result_for_pages = get_cached_result(resume_id)
        if cached_result_for_pages and cached_result_for_pages.get("code") == 200:
            metadata = cached_result_for_pages.get("metadata", {})
            if "pagesCount" in metadata:
                pages_count = metadata["pagesCount"]
                break
    
    # Prepare final response using basic_info as base if available
    final_result = {
        "code": 200,
        "message": "success",
        "data": {
            "jobId": "",
            "resumeId": final_resume_id,
            "result": merged_result
        },
        "metadata": {
            "processingTime": round(max_processing_time, 2),
            "pagesCount": pages_count,
            "textLength": os.path.getsize(resume_data.get('file_path', '')) if resume_data.get('file_path', '') and os.path.exists(resume_data.get('file_path', '')) else 0
        },
        "requestId": request_id,
        "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    }
    
    # Cache the merged result
    set_cached_result(final_resume_id, final_result)
    
    return final_result


async def get_task_by_id(task_id: str, request_id: str = None) -> Dict[str, Any]:
    """
    Query task status by task ID
    If task status is not completed, return task information
    If task status is completed, query cache by resume_id and return cached data
    """
    if request_id is None:
        request_id = f"req_{uuid.uuid4().hex}"
    
    with Session(engine) as session:
        task = crud.get_task_by_task_id(session=session, task_id=task_id)
        
        if not task:
            return {
                "code": 2005,
                "message": "Job not found",
                "error": {
                    "type": "NotFoundError",
                    "details": "The requested job does not exist"
                },
                "requestId": request_id,
                "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
            }
        
        if task.status == "completed":
            cached_result = get_cached_result(task.resume_id)
            
            if cached_result:
                return cached_result
            else:
                # If task is completed but no cached result, return task info with completed status
                return {
                    "code": 200,
                    "message": "success",
                    "data": {
                        "jobId": task.task_id,
                        "status": task.status,
                        "progress": task.progress,
                        "createdAt": task.created_at.isoformat() if task.created_at else None,
                        "completedAt": task.completed_at.isoformat() if task.completed_at else None,
                        "resultUrl": task.result_url
                    },
                    "requestId": request_id,
                    "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
                }
        else:
            return {
                "code": 200,
                "message": "success",
                "data": {
                    "jobId": task.task_id,
                    "status": task.status,
                    "progress": task.progress,
                    "createdAt": task.created_at.isoformat() if task.created_at else None,
                    "completedAt": task.completed_at.isoformat() if task.completed_at else None,
                    "resultUrl": task.result_url
                },
                "requestId": request_id,
                "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
            }
        

async def get_resumes_batch(resume_ids: list[str], request_id: str = None) -> Dict[str, Any]:
   """
   Get resume analysis results by resume IDs, call get_resume to get data and combine data into specified response format
   """
   if request_id is None:
       request_id = f"req_{uuid.uuid4().hex}"
   
   resumes = []
   not_found = []
   
   for resume_id in resume_ids:
       result = await get_resume_by_id(resume_id, request_id)
       
       if result.get("code") == 200:
           resume_data = result.get("data", {})
           resumes.append({
               "resumeId": resume_data.get("resumeId"),
               "result": resume_data.get("result", {}),
               "metadata": resume_data.get("metadata", {})
           })
       else:
           not_found.append(resume_id)
   
   response = {
       "code": 200,
       "message": "success",
       "data": {
           "resumes": resumes,
           "notFound": not_found
       },
       "requestId": request_id,
       "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
   }
   
   return response


async def get_jobs_batch(job_ids: list[str], request_id: str = None) -> Dict[str, Any]:
       """
       Get job status by job_ids, call get_task_by_id(task_id: str) to get data and combine data into specified response format
       """
       if request_id is None:
           request_id = f"req_{uuid.uuid4().hex}"
       
       jobs = []
       not_found = []
       
       for job_id in job_ids:
           result = await get_task_by_id(job_id, request_id)  # Pass request_id parameter
           
           if result.get("code") == 200:
               job_data = result.get("data", {})
               
               # Check if the cached result has both result and resumeId fields, indicating a completed task with results
               if ("result" in result.get("data", {}) and
                   "resumeId" in result.get("data", {}) and
                   result.get("code") == 200):
                   
                   with Session(engine) as session:
                       task = crud.get_task_by_task_id(session=session, task_id=job_id)
                       if task:
                           job_entry = {
                               "jobId": job_id,
                               "status": "completed",
                               "progress": 100,
                               "createdAt": task.created_at.isoformat() if task.created_at else None,
                               "completedAt": task.completed_at.isoformat() if task.completed_at else None,
                               "resumeId": job_data.get("resumeId"),
                               "result": job_data.get("result", {}),
                               "metadata": job_data.get("metadata", {})
                           }
                       else:
                           job_entry = {
                               "jobId": job_id,
                               "status": "completed",
                               "progress": 10,
                               "createdAt": None,
                               "completedAt": None,
                               "resumeId": job_data.get("resumeId"),
                               "result": job_data.get("result", {}),
                               "metadata": job_data.get("metadata", {})
                           }
               else:
                   job_entry = {
                       "jobId": job_data.get("jobId"),
                       "status": job_data.get("status"),
                       "progress": job_data.get("progress"),
                       "createdAt": job_data.get("createdAt"),
                       "completedAt": job_data.get("completedAt"),
                       "resultUrl": job_data.get("resultUrl")
                   }
               
               jobs.append(job_entry)
           else:
               not_found.append(job_id)
       
       response = {
           "code": 200,
           "message": "success",
           "data": {
               "jobs": jobs,
               "notFound": not_found
           },
           "requestId": request_id,  # Use passed request_id
           "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
       }
       
       return response