"""Registration of the six automation jobs.

The same registry is used at startup, when automation is enabled from the API,
and when it is disabled, so persisted APScheduler jobs cannot survive a disable.
"""

import logging

from app.scheduler import scheduler_service
from app.scheduler.constants import (
    AUTOMATION_JOB_IDS,
    JOB_GATHERING,
    JOB_KEYWORD_DISCOVERY,
    JOB_KEYWORD_EXPANSION,
    JOB_RELATIONSHIP_ANALYSIS,
    JOB_SUMMARY_GENERATION,
    JOB_TREND_ANALYSIS,
)
from app.scheduler.jobs import (
    job_gathering,
    job_keyword_discovery,
    job_keyword_expansion,
    job_relationship_analysis,
    job_summary_generation,
    job_trend_analysis_24h,
)

logger = logging.getLogger("threads_intelligence.scheduler_registry")

KEYWORD_DISCOVERY_INTERVAL_MINUTES = 6 * 60


def register_automation_jobs(interval_minutes: int) -> None:
    """Create or replace every automation job."""
    scheduler_service.add_interval_job(
        job_gathering, id=JOB_GATHERING, minutes=interval_minutes
    )
    scheduler_service.add_interval_job(
        job_keyword_discovery,
        id=JOB_KEYWORD_DISCOVERY,
        minutes=KEYWORD_DISCOVERY_INTERVAL_MINUTES,
    )
    scheduler_service.add_interval_job(
        job_keyword_expansion, id=JOB_KEYWORD_EXPANSION, minutes=interval_minutes
    )
    scheduler_service.add_interval_job(
        job_relationship_analysis,
        id=JOB_RELATIONSHIP_ANALYSIS,
        minutes=interval_minutes,
    )
    scheduler_service.add_interval_job(
        job_trend_analysis_24h, id=JOB_TREND_ANALYSIS, minutes=interval_minutes
    )
    scheduler_service.add_interval_job(
        job_summary_generation,
        id=JOB_SUMMARY_GENERATION,
        minutes=interval_minutes,
    )
    logger.info("Registered %d automation jobs.", len(AUTOMATION_JOB_IDS))


def remove_automation_jobs() -> None:
    """Remove every automation job from the running scheduler and job store."""
    for job_id in AUTOMATION_JOB_IDS:
        if scheduler_service.get_job(job_id) is not None:
            scheduler_service.remove_job(job_id)
    logger.info("Removed automation jobs.")


__all__ = ["register_automation_jobs", "remove_automation_jobs"]
