"""Job definitions for Phase 10 automation.

These functions are registered as APScheduler jobs. They delegate to
AutomationService which shares the same service layer used by manual triggers.
"""

import logging
from typing import Any

from app.api.dependencies import get_db_session
from app.scheduler.automation_service import AutomationService

logger = logging.getLogger("threads_intelligence.jobs")


def _execute(method_name: str, label: str, **kwargs: Any) -> dict:
    """Run one automation stage in its own database session."""
    db = next(get_db_session())
    service = AutomationService(db)
    try:
        result = getattr(service, method_name)(**kwargs)
        logger.info("Scheduled %s completed: %s", label, result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled %s job failed.", label)
        raise
    finally:
        service.close()


def job_gathering():
    """Scheduled gathering job."""
    return _execute("run_gathering", "gathering")


def job_keyword_discovery():
    """Scheduled keyword discovery job."""
    return _execute("run_keyword_discovery", "keyword discovery")


def job_keyword_expansion():
    """Scheduled keyword expansion job (runs after discovery)."""
    return _execute("run_keyword_expansion", "keyword expansion")


def job_relationship_analysis():
    """Scheduled relationship analysis job."""
    return _execute("run_relationship_analysis", "relationship analysis")


def job_trend_analysis(window: str = "24h"):
    """Scheduled trend snapshot job."""
    return _execute("run_trend_analysis", "trend analysis", window=window)


def job_trend_analysis_24h():
    """Wrapper for trend analysis with 24h window (serializable for job store)."""
    return job_trend_analysis(window="24h")


def job_summary_generation():
    """Scheduled summary generation job (runs after successful analysis)."""
    return _execute("run_summary_generation", "summary generation")


def run_job_by_id(job_id: int) -> None:
    """Execute a persisted job record in a fresh database session.

    Used by FastAPI BackgroundTasks so HTTP requests return immediately while
    the pipeline keeps running.
    """
    db = next(get_db_session())
    service = AutomationService(db)
    try:
        job = service.get_job(job_id)
        if not job:
            logger.warning("Job record %d not found; nothing to execute.", job_id)
            return
        result = service.run_job(job)
        logger.info(
            "Background job %d (%s) finished: %s",
            job_id,
            job.job_type,
            result.get("status"),
        )
    except Exception:
        logger.exception("Background job %d failed.", job_id)
    finally:
        service.close()


__all__ = [
    "job_gathering",
    "job_keyword_discovery",
    "job_keyword_expansion",
    "job_relationship_analysis",
    "job_trend_analysis",
    "job_summary_generation",
    "run_job_by_id",
]
