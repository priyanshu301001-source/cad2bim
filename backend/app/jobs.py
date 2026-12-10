import uuid
import time
import logging
from typing import Dict, Any, Optional
from enum import Enum

logger = logging.getLogger("cad2bim.jobs")

class JobStatus(str, Enum):
    PENDING = "pending"
    PARSING = "parsing"
    CLASSIFYING = "classifying"
    EXTRUDING = "extruding"
    COMPLETED = "completed"
    FAILED = "failed"

JOBS_DB: Dict[str, Dict[str, Any]] = {}

def create_job(filename: str, file_bytes: bytes) -> str:
    job_id = str(uuid.uuid4())
    JOBS_DB[job_id] = {
        "job_id": job_id,
        "filename": filename,
        "file_bytes": file_bytes,
        "status": JobStatus.PENDING,
        "progress": 0,
        "stage": "Uploaded DXF file",
        "created_at": time.time(),
        "parsed_dxf": None,
        "layer_summary": None,
        "layer_mappings": None,
        "geometry_data": None,
        "error": None
    }
    return job_id

def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    return JOBS_DB.get(job_id)

def update_job_status(job_id: str, status: JobStatus, progress: int, stage: str, error: Optional[Dict[str, Any]] = None):
    if job_id in JOBS_DB:
        JOBS_DB[job_id]["status"] = status
        JOBS_DB[job_id]["progress"] = progress
        JOBS_DB[job_id]["stage"] = stage
        if error:
            JOBS_DB[job_id]["error"] = error
        logger.info(f"Job {job_id} -> {status.value} [{progress}%]: {stage}")
