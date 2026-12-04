"""Gathering routes (Phase 10 automation).

Endpoints:
- POST /gathering/start — manual trigger gathering
- POST /gathering/stop — stop/cancel current job
- GET /gathering/status — current automation status
- GET /gathering/history — job history
- GET /gathering/{job_id} — detail job
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.scheduler import scheduler_service
from app.scheduler.automation_service import AutomationService
from app.scheduler.jobs import job_gathering

router = APIRouter(prefix="/gathering", tags=["Gathering"])


@router.post("/start", status_code=status.HTTP_202_ACCEPTED)
def start_gathering(db: Session = Depends(get_db_session)):
    """Manually trigger a gathering cycle."""
    service = AutomationService(db)
    try:
        result = service.run_gathering()
        return result
    finally:
        service.close()


@router.post("/stop", status_code=status.HTTP_200_OK)
def stop_gathering():
    """Stop/disable automation (pause scheduled jobs)."""
    scheduler_service.pause_job("gathering_job")
    return {"status": "paused", "message": "Gathering job paused (automation disabled)."}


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
        history = service.get_gathering_history(limit=1000)
        for j in history:
            if j["id"] == job_id:
                return j
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Gathering job {job_id} not found.",
        )
    finally:
        service.close()


__all__ = ["router"]
