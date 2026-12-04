"""Automation routes (Phase 10).

Endpoints:
- POST /automation/toggle — enable/disable automation
- GET /automation/status — automation settings
- PUT /automation/settings — update automation settings (interval)
- POST /automation/trigger/{job_id} — manually trigger a scheduled job
- POST /automation/full-pipeline — run full pipeline manually
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.scheduler import scheduler_service
from app.scheduler.automation_service import AutomationService
from app.scheduler.jobs import (
    job_gathering,
    job_keyword_discovery,
    job_keyword_expansion,
    job_relationship_analysis,
    job_trend_analysis_24h,
    job_summary_generation,
)
from app.models.setting import Setting

router = APIRouter(prefix="/automation", tags=["Automation"])


_JOB_MAP = {
    "gathering": job_gathering,
    "keyword_discovery": job_keyword_discovery,
    "keyword_expansion": job_keyword_expansion,
    "relationship_analysis": job_relationship_analysis,
    "trend_analysis": job_trend_analysis_24h,
    "summary_generation": job_summary_generation,
}


@router.post("/toggle")
def toggle_automation(enable: bool = Query(..., description="Enable or disable automation")):
    """Enable or disable automation. When enabled, scheduled jobs are restored."""
    db = next(get_db_session())
    try:
        row = db.query(Setting).filter(Setting.setting_key == "automation_enabled").first()
        if row:
            row.setting_value = "true" if enable else "false"
            row.updated_at = datetime.now(tz=timezone.utc)
        else:
            row = Setting(
                setting_key="automation_enabled",
                setting_value="true" if enable else "false",
            )
            db.add(row)
        db.commit()
    finally:
        db.close()

    if enable:
        # Restore scheduled jobs
        db2 = next(get_db_session())
        try:
            interval_row = (
                db2.query(Setting).filter(
                    Setting.setting_key == "gathering_interval_minutes"
                ).first()
            )
            interval_minutes = int(interval_row.setting_value) if interval_row else 60

            if not scheduler_service.started:
                scheduler_service.start()

            scheduler_service.add_interval_job(
                job_gathering, id="gathering_job", minutes=interval_minutes
            )
            scheduler_service.add_interval_job(
                job_keyword_discovery, id="keyword_discovery_job", minutes=6 * 60
            )
            scheduler_service.add_interval_job(
                job_keyword_expansion,
                id="keyword_expansion_job",
                minutes=interval_minutes,
            )
            scheduler_service.add_interval_job(
                job_relationship_analysis,
                id="relationship_analysis_job",
                minutes=interval_minutes,
            )
            scheduler_service.add_interval_job(
                job_trend_analysis_24h,
                id="trend_analysis_job",
                minutes=interval_minutes,
            )
            scheduler_service.add_interval_job(
                job_summary_generation,
                id="summary_generation_job",
                minutes=interval_minutes,
            )
        finally:
            db2.close()
    else:
        # Pause all jobs
        for job_id in _JOB_MAP.keys():
            scheduler_service.pause_job(job_id)

    return {
        "automation_enabled": enable,
        "message": f"Automation {'enabled' if enable else 'disabled'}.",
    }


@router.get("/status")
def automation_status():
    """Return automation settings and scheduler status."""
    db = next(get_db_session())
    try:
        enabled_row = (
            db.query(Setting).filter(Setting.setting_key == "automation_enabled").first()
        )
        interval_row = (
            db.query(Setting).filter(
                Setting.setting_key == "gathering_interval_minutes"
            ).first()
        )
    finally:
        db.close()

    enabled = enabled_row.setting_value.lower() == "true" if enabled_row else False
    interval = int(interval_row.setting_value) if interval_row else 60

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
):
    """Update automation settings."""
    if gathering_interval_minutes < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Minimum interval is 5 minutes.",
        )

    db = next(get_db_session())
    try:
        row = (
            db.query(Setting).filter(
                Setting.setting_key == "gathering_interval_minutes"
            ).first()
        )
        if row:
            row.setting_value = str(gathering_interval_minutes)
            row.updated_at = datetime.now(tz=timezone.utc)
        else:
            row = Setting(
                setting_key="gathering_interval_minutes",
                setting_value=str(gathering_interval_minutes),
            )
            db.add(row)
        db.commit()
    finally:
        db.close()

    # If scheduler is running, update the gathering job interval
    if scheduler_service.started:
        try:
            job = scheduler_service.get_job("gathering_job")
            if job:
                job.modify(trigger__minutes=gathering_interval_minutes)
        except Exception:
            pass  # Job may not exist yet; settings are still saved

    return {
        "gathering_interval_minutes": gathering_interval_minutes,
        "message": "Automation settings updated.",
    }


@router.post("/trigger/{job_id}")
def trigger_job(job_id: str):
    """Manually trigger a scheduled job to run now."""
    if job_id not in _JOB_MAP:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found.",
        )
    try:
        result = _JOB_MAP[job_id]()
        return {"job_id": job_id, "status": "triggered", "result": result}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )


@router.post("/full-pipeline", status_code=status.HTTP_202_ACCEPTED)
def run_full_pipeline(db: Session = Depends(get_db_session)):
    """Run the full pipeline manually (all stages)."""
    service = AutomationService(db)
    try:
        result = service.run_full_pipeline()
        return result
    finally:
        service.close()


__all__ = ["router"]
