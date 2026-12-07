"""Automation routes.

Endpoints:
- POST /automation/toggle — enable/disable automation permanently
- GET /automation/status — automation settings and scheduler jobs
- PUT /automation/settings — update automation interval
- POST /automation/trigger/{job_id} — queue a scheduled job in the background
- POST /automation/full-pipeline — queue the full pipeline in the background
- GET /automation/jobs/{job_id} — poll a queued/running job
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.gathering_job import GatheringJob
from app.scheduler import scheduler_service
from app.scheduler.automation_service import AutomationService
from app.scheduler.jobs import run_job_by_id

router = APIRouter(prefix="/automation", tags=["Automation"])

# API aliases accept both the short name and the scheduler job id.
JOB_TYPE_ALIASES = {
    "gathering": "gathering",
    "gathering_job": "gathering",
    "keyword_discovery": "keyword_discovery",
    "keyword_discovery_job": "keyword_discovery",
    "keyword_expansion": "keyword_expansion",
    "keyword_expansion_job": "keyword_expansion",
    "relationship_analysis": "relationship_analysis",
    "relationship_analysis_job": "relationship_analysis",
    "trend_analysis": "trend_analysis",
    "trend_analysis_job": "trend_analysis",
    "summary_generation": "summary_generation",
    "summary_generation_job": "summary_generation",
    "full_pipeline": "full_pipeline",
    "full-pipeline": "full_pipeline",
}


def _serialize_job(job: GatheringJob) -> dict:
    return {
        "id": job.id,
        "job_type": job.job_type,
        "status": job.status,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "total_requests": job.total_requests,
        "total_collected": job.total_collected,
        "total_duplicates": job.total_duplicates,
        "error_message": job.error_message,
    }


@router.post("/toggle")
def toggle_automation(
    enable: bool = Query(..., description="Enable or disable automation"),
    db: Session = Depends(get_db_session),
):
    """Enable or disable automation.

    Disabling removes the persisted jobs so they cannot resume after restart.
    """
    service = AutomationService(db)
    try:
        if enable:
            service.enable_automation()
        else:
            service.disable_automation()
    finally:
        service.close()

    return {
        "automation_enabled": enable,
        "message": f"Automation {'enabled' if enable else 'disabled'}.",
    }


@router.get("/status")
def automation_status(db: Session = Depends(get_db_session)):
    """Return automation settings and scheduler status."""
    service = AutomationService(db)
    try:
        enabled = service.is_automation_enabled()
        interval = service.get_gathering_interval_minutes()
    finally:
        service.close()

    job_list = []
    for job in scheduler_service.get_jobs():
        job_list.append(
            {
                "id": job.id,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger),
            }
        )

    return {
        "automation_enabled": enabled,
        "gathering_interval_minutes": interval,
        "scheduler_running": scheduler_service.started,
        "jobs": job_list,
    }


@router.put("/settings")
def automation_settings(
    gathering_interval_minutes: int = Query(
        ..., ge=5, description="Gathering interval in minutes (min 5)"
    ),
    db: Session = Depends(get_db_session),
):
    """Update automation settings and re-register jobs when enabled."""
    service = AutomationService(db)
    try:
        service.set_gathering_interval_minutes(gathering_interval_minutes)
        if service.is_automation_enabled():
            service.enable_automation()
    finally:
        service.close()

    return {
        "gathering_interval_minutes": gathering_interval_minutes,
        "message": "Automation settings updated.",
    }


@router.post("/trigger/{job_id}", status_code=status.HTTP_202_ACCEPTED)
def trigger_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db_session),
):
    """Queue a single job and return its job record immediately."""
    job_type = JOB_TYPE_ALIASES.get(job_id)
    if job_type is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found.",
        )

    service = AutomationService(db)
    try:
        job = service.create_job_record(job_type)
        record_id = job.id
    finally:
        service.close()

    background_tasks.add_task(run_job_by_id, record_id)
    return {
        "job_id": record_id,
        "job_type": job_type,
        "status": "PENDING",
        "message": f"Job {job_type} dijadwalkan.",
    }


@router.post("/full-pipeline", status_code=status.HTTP_202_ACCEPTED)
def run_full_pipeline(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db_session),
):
    """Queue the full pipeline and return its job record immediately."""
    service = AutomationService(db)
    try:
        job = service.create_job_record("full_pipeline")
        record_id = job.id
    finally:
        service.close()

    background_tasks.add_task(run_job_by_id, record_id)
    return {
        "job_id": record_id,
        "status": "PENDING",
        "message": "Full pipeline dijadwalkan.",
    }


@router.get("/jobs")
def list_jobs(
    limit: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db_session),
):
    """List recent pipeline jobs for polling/audit."""
    service = AutomationService(db)
    try:
        return service.get_gathering_history(limit=limit)
    finally:
        service.close()


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db_session)):
    """Return a single pipeline job so the frontend can poll its status."""
    service = AutomationService(db)
    try:
        job = service.get_job(job_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job {job_id} not found.",
            )
        return _serialize_job(job)
    finally:
        service.close()


__all__ = ["router"]
