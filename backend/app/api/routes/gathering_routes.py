"""Gathering routes (manual triggers and history).

Endpoints:
- POST /gathering/start — queue a gathering run in the background
- POST /gathering/stop — disable automation and remove scheduled jobs
- GET /gathering/status — current scheduler status
- GET /gathering/history — job history
- GET /gathering/{job_id} — detail job
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.scheduler import scheduler_service
from app.scheduler.automation_service import AutomationService
from app.scheduler.jobs import run_job_by_id

router = APIRouter(prefix="/gathering", tags=["Gathering"])


@router.post("/start", status_code=status.HTTP_202_ACCEPTED)
def start_gathering(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db_session),
):
    """Queue a gathering cycle and return its job record immediately."""
    service = AutomationService(db)
    try:
        job = service.create_job_record("gathering")
        record_id = job.id
    finally:
        service.close()

    background_tasks.add_task(run_job_by_id, record_id)
    return {
        "job_id": record_id,
        "status": "PENDING",
        "message": "Gathering dijadwalkan.",
    }


@router.post("/stop", status_code=status.HTTP_200_OK)
def stop_gathering(db: Session = Depends(get_db_session)):
    """Disable automation permanently and remove persisted jobs."""
    service = AutomationService(db)
    try:
        service.disable_automation()
    finally:
        service.close()
    return {
        "status": "disabled",
        "message": "Automation disabled and scheduled jobs removed.",
    }


@router.get("/status")
def gathering_status():
    """Return current scheduler and automation status."""
    jobs = scheduler_service.get_jobs()
    job_list = []
    for j in jobs:
        job_list.append(
            {
                "id": j.id,
                "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None,
                "trigger": str(j.trigger),
            }
        )
    return {
        "scheduler_running": scheduler_service.started,
        "jobs": job_list,
    }


@router.get("/history")
def gathering_history(limit: int = 50, db: Session = Depends(get_db_session)):
    """Return gathering job history."""
    service = AutomationService(db)
    try:
        return service.get_gathering_history(limit=limit)
    finally:
        service.close()


@router.get("/{job_id}")
def get_gathering_job(job_id: int, db: Session = Depends(get_db_session)):
    """Return detail of a gathering job."""
    service = AutomationService(db)
    try:
        job = service.get_job(job_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Gathering job {job_id} not found.",
            )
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
    finally:
        service.close()


__all__ = ["router"]
