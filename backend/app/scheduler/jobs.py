"""Job definitions for Phase 10 automation.

These functions are registered as APScheduler jobs. They delegate to
AutomationService which shares the same service layer used by manual triggers.
"""

import logging
from typing import Optional

from app.api.dependencies import get_db_session
from app.scheduler.automation_service import AutomationService

logger = logging.getLogger("threads_intelligence.jobs")


def job_gathering():
    """Scheduled gathering job."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_gathering()
        logger.info("Scheduled gathering completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled gathering job failed.")
        raise
    finally:
        service.close()


def job_keyword_discovery():
    """Scheduled keyword discovery job."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_keyword_discovery()
        logger.info("Scheduled keyword discovery completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled keyword discovery job failed.")
        raise
    finally:
        service.close()


def job_keyword_expansion():
    """Scheduled keyword expansion job (runs after discovery)."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_keyword_expansion()
        logger.info("Scheduled keyword expansion completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled keyword expansion job failed.")
        raise
    finally:
        service.close()


def job_relationship_analysis():
    """Scheduled relationship analysis job."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_relationship_analysis()
        logger.info("Scheduled relationship analysis completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled relationship analysis job failed.")
        raise
    finally:
        service.close()


def job_trend_analysis(window: str = "24h"):
    """Scheduled trend snapshot job."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_trend_analysis(window=window)
        logger.info("Scheduled trend analysis completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled trend analysis job failed.")
        raise
    finally:
        service.close()


def job_trend_analysis_24h():
    """Wrapper for trend analysis with 24h window (serializable for job store)."""
    return job_trend_analysis(window="24h")


def job_summary_generation():
    """Scheduled summary generation job (runs after successful analysis)."""
    db = next(get_db_session())
    try:
        service = AutomationService(db)
        result = service.run_summary_generation()
        logger.info("Scheduled summary generation completed: %s", result.get("status"))
        return result
    except Exception:
        logger.exception("Scheduled summary generation job failed.")
        raise
    finally:
        service.close()


__all__ = [
    "job_gathering",
    "job_keyword_discovery",
    "job_keyword_expansion",
    "job_relationship_analysis",
    "job_trend_analysis",
    "job_summary_generation",
]
