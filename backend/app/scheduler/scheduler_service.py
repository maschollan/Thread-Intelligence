"""APScheduler service for Phase 10 automation.

Provides:
- APScheduler instance with SQLAlchemy job store (persists across restarts)
- Job locking to prevent overlapping executions
- Add/remove/pause/resume jobs
- Manual trigger and automation toggle
- Restart recovery (check unfinished jobs)
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from pytz import timezone as pytz_timezone

from app.core.config import settings
from app.database.session import engine

logger = logging.getLogger("threads_intelligence.scheduler")

_JOBSTORE_TABLE = "apscheduler_jobs"


class SchedulerService:
    """Wrapper around APScheduler with persistent job store and locking."""

    def __init__(self):
        self._scheduler: Optional[BackgroundScheduler] = None
        self._started = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self, paused: bool = False) -> None:
        """Start the scheduler (idempotent).

        ``paused=True`` lets startup remove stale persisted jobs before any
        missed run can fire.
        """
        if self._started:
            logger.warning("Scheduler already started.")
            return

        jobstores = {
            "default": SQLAlchemyJobStore(url=settings.DATABASE_URL, tablename=_JOBSTORE_TABLE),
        }
        executors = {
            "default": ThreadPoolExecutor(max_workers=3),
        }
        job_defaults = {
            "coalesce": True,
            "max_instances": 1,  # job locking: no overlapping execution
            "misfire_grace_time": 300,
        }

        self._scheduler = BackgroundScheduler(
            jobstores=jobstores,
            executors=executors,
            job_defaults=job_defaults,
            timezone=pytz_timezone("Asia/Jakarta"),
        )

        self._scheduler.start(paused=paused)
        self._started = True
        logger.info("APScheduler started with persistent job store (paused=%s).", paused)

    def resume(self) -> None:
        """Resume a scheduler that was started paused."""
        if self._scheduler and self._started:
            self._scheduler.resume()
            logger.info("APScheduler resumed.")

    def shutdown(self) -> None:
        """Shutdown the scheduler gracefully."""
        if self._scheduler and self._started:
            self._scheduler.shutdown(wait=False)
            self._started = False
            logger.info("APScheduler shut down.")

    @property
    def started(self) -> bool:
        return self._started

    @property
    def scheduler(self) -> Optional[BackgroundScheduler]:
        return self._scheduler

    # ------------------------------------------------------------------
    # Job management
    # ------------------------------------------------------------------
    def add_interval_job(
        self,
        func,
        id: str,
        minutes: int,
        args: Optional[list] = None,
        replace_existing: bool = True,
    ):
        """Add or update an interval-based job."""
        if not self._started:
            raise RuntimeError("Scheduler not started.")
        return self._scheduler.add_job(
            func,
            trigger=IntervalTrigger(minutes=minutes),
            id=id,
            args=args or [],
            replace_existing=replace_existing,
        )

    def add_cron_job(
        self,
        func,
        id: str,
        hour: int,
        minute: int = 0,
        args: Optional[list] = None,
        replace_existing: bool = True,
    ):
        """Add or update a cron-based job (daily at HH:MM)."""
        if not self._started:
            raise RuntimeError("Scheduler not started.")
        return self._scheduler.add_job(
            func,
            trigger=CronTrigger(hour=hour, minute=minute),
            id=id,
            args=args or [],
            replace_existing=replace_existing,
        )

    def remove_job(self, id: str) -> None:
        """Remove a job by id."""
        if not self._started:
            return
        try:
            self._scheduler.remove_job(id)
        except Exception:
            logger.warning("Job %s not found for removal.", id)

    def pause_job(self, id: str) -> None:
        """Pause (disable) a job."""
        if not self._started:
            return
        try:
            self._scheduler.pause_job(id)
            logger.info("Job %s paused.", id)
        except Exception:
            logger.warning("Job %s not found for pause.", id)

    def resume_job(self, id: str) -> None:
        """Resume (enable) a job."""
        if not self._started:
            return
        try:
            self._scheduler.resume_job(id)
            logger.info("Job %s resumed.", id)
        except Exception:
            logger.warning("Job %s not found for resume.", id)

    def get_jobs(self):
        """List all scheduled jobs."""
        if not self._started:
            return []
        return self._scheduler.get_jobs()

    def get_job(self, id: str):
        """Get a job by id."""
        if not self._started:
            return None
        return self._scheduler.get_job(id)

    def trigger_job(self, id: str):
        """Manually trigger a job to run now."""
        if not self._started:
            raise RuntimeError("Scheduler not started.")
        job = self._scheduler.get_job(id)
        if not job:
            raise ValueError(f"Job {id} not found.")
        job.modify(next_run_time=datetime.now(tz=pytz_timezone("Asia/Jakarta")))
        logger.info("Manually triggered job %s.", id)

    # ------------------------------------------------------------------
    # Restart recovery
    # ------------------------------------------------------------------
    def recover_unfinished_jobs(self) -> None:
        """On application start, check for unfinished jobs and mark them stale.

        APScheduler with SQLAlchemyJobStore persists jobs across restarts.
        Jobs that were RUNNING when the app crashed will remain in the job store
        but the scheduler will resume them on next run. We log them for audit.
        """
        if not self._started:
            return
        jobs = self._scheduler.get_jobs()
        logger.info("Recovered %d persistent jobs from job store.", len(jobs))
        for job in jobs:
            logger.info("  Job: id=%s, next_run=%s, trigger=%s", job.id, job.next_run_time, str(job.trigger))


# Singleton instance
scheduler_service = SchedulerService()

__all__ = ["SchedulerService", "scheduler_service"]
