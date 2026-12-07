"""Automation service for the gathering and analysis pipeline.

Orchestrates gathering/search -> keyword discovery -> relationship -> trend ->
summary. The same service layer is shared by manual triggers and scheduled jobs.

Job statuses (PLAN.md sections 5.3 and 15):
- PENDING, RUNNING, COMPLETED, PARTIAL, FAILED, CANCELLED
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.gathering_job import GatheringJob
from app.models.keyword import Keyword
from app.models.post import Post
from app.models.reply import Reply
from app.models.setting import Setting
from app.scheduler import scheduler_service
from app.scheduler.constants import (
    JOB_GATHERING,
    JOB_KEYWORD_DISCOVERY,
    JOB_KEYWORD_EXPANSION,
    JOB_RELATIONSHIP_ANALYSIS,
    JOB_SUMMARY_GENERATION,
    JOB_TREND_ANALYSIS,
)
from app.services.gathering.threads_client import (
    ThreadsAuthRequiredError,
    ThreadsClient,
    build_threads_client,
)
from app.services.keywords.keyword_service import KeywordDiscoveryService
from app.services.keywords.search_expansion_service import SearchExpansionService
from app.services.relationships.relationship_service import RelationshipService
from app.services.summarization.summary_service import SummaryService
from app.services.trends.trend_service import TrendService

logger = logging.getLogger("threads_intelligence.automation")

# Default schedule (PLAN.md section 15.1)
DEFAULT_GATHERING_INTERVAL_MINUTES = 60
DEFAULT_KEYWORD_DISCOVERY_INTERVAL_HOURS = 6
DEFAULT_TREND_SNAPSHOT_INTERVAL_MINUTES = 60

# Backwards-compatible alias.
JOB_TREND_SNAPSHOT = JOB_TREND_ANALYSIS

FATAL_PIPELINE_STAGES = ("gathering", "keyword_discovery")


class AutomationService:
    """Orchestrates the full data pipeline."""

    def __init__(self, db: Optional[Session] = None):
        self.db = db or next(get_db_session())

    def close(self):
        try:
            self.db.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Settings helpers
    # ------------------------------------------------------------------
    def _get_setting(self, key: str, default: str) -> str:
        row = self.db.query(Setting).filter(Setting.setting_key == key).first()
        return row.setting_value if row else default

    def _set_setting(self, key: str, value: str) -> None:
        row = self.db.query(Setting).filter(Setting.setting_key == key).first()
        if row:
            row.setting_value = value
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = Setting(setting_key=key, setting_value=value)
            self.db.add(row)
        self.db.commit()

    def get_gathering_interval_minutes(self) -> int:
        try:
            return int(self._get_setting("gathering_interval_minutes", str(DEFAULT_GATHERING_INTERVAL_MINUTES)))
        except ValueError:
            return DEFAULT_GATHERING_INTERVAL_MINUTES

    def set_gathering_interval_minutes(self, minutes: int) -> None:
        self._set_setting("gathering_interval_minutes", str(minutes))

    def is_automation_enabled(self) -> bool:
        val = self._get_setting("automation_enabled", "false")
        return val.lower() == "true"

    def set_automation_enabled(self, enabled: bool) -> None:
        self._set_setting("automation_enabled", "true" if enabled else "false")

    def enable_automation(self) -> None:
        """Persist the enabled flag and (re)register every scheduled job."""
        from app.scheduler.registry import register_automation_jobs

        self.set_automation_enabled(True)
        if not scheduler_service.started:
            scheduler_service.start()
        register_automation_jobs(self.get_gathering_interval_minutes())

    def disable_automation(self) -> None:
        """Persist the disabled flag and remove persisted jobs.

        Removing (not only pausing) is important because APScheduler restores
        jobs from its SQLAlchemy job store on the next startup.
        """
        from app.scheduler.registry import remove_automation_jobs

        self.set_automation_enabled(False)
        remove_automation_jobs()

    # ------------------------------------------------------------------
    # Job records
    # ------------------------------------------------------------------
    def create_job_record(self, job_type: str) -> GatheringJob:
        """Create a PENDING job record and commit it immediately."""
        job = GatheringJob(
            job_type=job_type,
            status="PENDING",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def get_job(self, job_id: int) -> Optional[GatheringJob]:
        return self.db.query(GatheringJob).filter(GatheringJob.id == job_id).first()

    def _create_gathering_job_record(self, job_type: str) -> GatheringJob:
        return self.create_job_record(job_type)

    def _update_gathering_job(
        self,
        job: GatheringJob,
        status: str,
        total_requests: Optional[int] = None,
        total_collected: Optional[int] = None,
        total_duplicates: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        job.status = status
        if job.started_at is None:
            job.started_at = datetime.now(timezone.utc)
        if status in ("COMPLETED", "PARTIAL", "FAILED", "CANCELLED"):
            job.completed_at = datetime.now(timezone.utc)
        if total_requests is not None:
            job.total_requests = total_requests
        if total_collected is not None:
            job.total_collected = total_collected
        if total_duplicates is not None:
            job.total_duplicates = total_duplicates
        if error_message is not None:
            job.error_message = error_message
        self.db.commit()

    # ------------------------------------------------------------------
    # Async helpers
    # ------------------------------------------------------------------
    @staticmethod
    async def _run_search_all(
        service: SearchExpansionService,
        client: ThreadsClient,
        **kwargs,
    ) -> dict:
        """Run search expansion and always close the HTTP client."""
        try:
            return await service.search_all_keywords(client=client, **kwargs)
        finally:
            await client.close()

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------
    def run_gathering(
        self,
        max_posts_per_keyword: int = 25,
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 1: gather posts through the Threads keyword search API."""
        job = job or self._create_gathering_job_record("gathering")
        try:
            self._update_gathering_job(job, status="RUNNING")

            try:
                client = build_threads_client(self.db)
            except ThreadsAuthRequiredError as exc:
                self._update_gathering_job(
                    job, status="FAILED", error_message=str(exc)
                )
                return {
                    "job_id": job.id,
                    "status": "FAILED",
                    "error": str(exc),
                }

            # Gathering cannot search without keywords. Discover them first
            # when the database has none yet.
            if self.db.query(Keyword).count() == 0:
                discovery = self.run_keyword_discovery()
                if (
                    discovery.get("status") == "FAILED"
                    or discovery.get("keywords_discovered", 0) == 0
                ):
                    message = (
                        "Belum ada keyword untuk dicari. Impor data terlebih "
                        "dahulu atau jalankan penemuan kata kunci."
                    )
                    self._update_gathering_job(
                        job, status="FAILED", error_message=message
                    )
                    return {
                        "job_id": job.id,
                        "status": "FAILED",
                        "error": message,
                        "discovery": discovery,
                    }

            service = SearchExpansionService(self.db)
            result = asyncio.run(
                self._run_search_all(
                    service,
                    client,
                    max_posts_per_keyword=max_posts_per_keyword,
                )
            )

            total_collected = sum(
                int(item.get("posts_collected", 0))
                for item in result.get("results", [])
            )
            total_duplicates = sum(
                int(item.get("duplicates_skipped", 0))
                for item in result.get("results", [])
            )
            status = result.get("status", "FAILED")
            self._update_gathering_job(
                job,
                status=status,
                total_requests=result.get("searched_count", 0),
                total_collected=total_collected,
                total_duplicates=total_duplicates,
            )
            return {
                "job_id": job.id,
                "status": status,
                "searched_count": result.get("searched_count", 0),
                "budget_remaining": result.get("budget_remaining", 0),
                "total_collected": total_collected,
                "results": result.get("results", []),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Gathering job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_keyword_discovery(
        self,
        top_n: int = 20,
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 2: keyword discovery from gathered posts and replies."""
        job = job or self._create_gathering_job_record("keyword_discovery")
        try:
            self._update_gathering_job(job, status="RUNNING")

            posts = self.db.query(Post).all()
            texts = [
                post.content or post.cleaned_content
                for post in posts
                if (post.content or post.cleaned_content)
            ]

            replies = self.db.query(Reply).all()
            texts.extend(
                reply.content or reply.cleaned_content
                for reply in replies
                if (reply.content or reply.cleaned_content)
            )

            if not texts:
                message = "Belum ada data post atau reply untuk dianalisis."
                self._update_gathering_job(
                    job, status="FAILED", error_message=message
                )
                return {
                    "job_id": job.id,
                    "status": "FAILED",
                    "keywords_discovered": 0,
                    "error": message,
                }

            service = KeywordDiscoveryService(self.db)
            result = service.discover_keywords(
                texts=texts,
                top_n=top_n,
                batch_type="scheduled_discovery",
            )
            keywords_discovered = len(result.get("keywords", []))
            status = "COMPLETED" if keywords_discovered > 0 else "FAILED"
            error_message = (
                None
                if keywords_discovered > 0
                else "Tidak ada keyword yang ditemukan dari data yang ada."
            )

            self._update_gathering_job(
                job,
                status=status,
                total_collected=keywords_discovered,
                error_message=error_message,
            )
            return {
                "job_id": job.id,
                "status": status,
                "keywords_discovered": keywords_discovered,
                "message": result.get("message", ""),
                "error": error_message,
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Keyword discovery job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_keyword_expansion(
        self,
        request_budget: int = 50,
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 3: search all discovered keywords through the Threads API."""
        job = job or self._create_gathering_job_record("keyword_expansion")
        try:
            self._update_gathering_job(job, status="RUNNING")

            try:
                client = build_threads_client(self.db)
            except ThreadsAuthRequiredError as exc:
                self._update_gathering_job(
                    job, status="FAILED", error_message=str(exc)
                )
                return {
                    "job_id": job.id,
                    "status": "FAILED",
                    "error": str(exc),
                }

            service = SearchExpansionService(self.db)
            result = asyncio.run(
                self._run_search_all(
                    service,
                    client,
                    request_budget=request_budget,
                )
            )

            total_collected = sum(
                int(item.get("posts_collected", 0))
                for item in result.get("results", [])
            )
            self._update_gathering_job(
                job,
                status=result.get("status", "FAILED"),
                total_requests=result.get("searched_count", 0),
                total_collected=total_collected,
            )
            return {
                "job_id": job.id,
                "status": result.get("status", "FAILED"),
                "searched_count": result.get("searched_count", 0),
                "budget_remaining": result.get("budget_remaining", 0),
                "total_collected": total_collected,
                "results": result.get("results", []),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Keyword expansion job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_relationship_analysis(
        self,
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 4: keyword relationship analysis (co-occurrence, Jaccard)."""
        job = job or self._create_gathering_job_record("relationship_analysis")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = RelationshipService(self.db)
            result = service.calculate_cooccurrence(commit=True)

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "relationships_calculated": result.get("total_pairs", 0),
                "message": result.get("message", ""),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Relationship analysis job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_trend_analysis(
        self,
        window: str = "24h",
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 5: trend analysis (national + regional snapshots)."""
        job = job or self._create_gathering_job_record("trend_analysis")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = TrendService(self.db)
            national = service.get_national_trends(window=window, limit=20)

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "window": window,
                "national_trends": national.get("total_keywords", 0),
                "message": national.get("message", f"Trend analysis completed for window {window}."),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Trend analysis job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_summary_generation(
        self,
        job: Optional[GatheringJob] = None,
    ) -> dict:
        """Stage 6: rule-based summary generation."""
        job = job or self._create_gathering_job_record("summary_generation")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = SummaryService(self.db)
            result = service.generate_summary(
                summary_type="general", top_n=5, max_sentences=5, commit=True
            )

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "summary_type": result.get("summary_type", "general"),
                "message": result.get("message", ""),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Summary generation job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def run_full_pipeline(self, job: Optional[GatheringJob] = None) -> dict:
        """Run every stage sequentially and report honest per-stage results."""
        job = job or self._create_gathering_job_record("full_pipeline")
        self._update_gathering_job(job, status="RUNNING")

        results = {}
        results["gathering"] = self.run_gathering()
        results["keyword_discovery"] = self.run_keyword_discovery()
        results["relationship_analysis"] = self.run_relationship_analysis()
        results["trend_analysis"] = self.run_trend_analysis()
        results["summary_generation"] = self.run_summary_generation()

        failed = [name for name, value in results.items() if value.get("status") == "FAILED"]
        fatal_failed = [name for name in failed if name in FATAL_PIPELINE_STAGES]

        if fatal_failed:
            overall = "FAILED"
        elif failed:
            overall = "PARTIAL"
        else:
            overall = "COMPLETED"

        error_message = (
            f"Tahap gagal: {', '.join(failed)}" if failed else None
        )
        self._update_gathering_job(
            job, status=overall, error_message=error_message
        )
        return {
            "job_id": job.id,
            "status": overall,
            "stages": results,
            "failed_stages": failed,
            "message": f"Full pipeline {overall.lower()}.",
        }

    def run_job(self, job: GatheringJob) -> dict:
        """Dispatch a persisted job record to the matching stage."""
        runners = {
            "gathering": self.run_gathering,
            "keyword_discovery": self.run_keyword_discovery,
            "keyword_expansion": self.run_keyword_expansion,
            "relationship_analysis": self.run_relationship_analysis,
            "trend_analysis": self.run_trend_analysis,
            "summary_generation": self.run_summary_generation,
            "full_pipeline": self.run_full_pipeline,
        }
        runner = runners.get(job.job_type)
        if runner is None:
            message = f"Unknown job type: {job.job_type}"
            self._update_gathering_job(job, status="FAILED", error_message=message)
            return {"job_id": job.id, "status": "FAILED", "error": message}
        return runner(job=job)

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def get_gathering_history(self, limit: int = 50) -> list[dict]:
        """Return recent gathering job history."""
        jobs = (
            self.db.query(GatheringJob)
            .order_by(GatheringJob.started_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                "total_requests": j.total_requests,
                "total_collected": j.total_collected,
                "total_duplicates": j.total_duplicates,
                "error_message": j.error_message,
            }
            for j in jobs
        ]


__all__ = [
    "AutomationService",
    "JOB_GATHERING",
    "JOB_KEYWORD_DISCOVERY",
    "JOB_KEYWORD_EXPANSION",
    "JOB_RELATIONSHIP_ANALYSIS",
    "JOB_TREND_ANALYSIS",
    "JOB_TREND_SNAPSHOT",
    "JOB_SUMMARY_GENERATION",
    "DEFAULT_GATHERING_INTERVAL_MINUTES",
    "DEFAULT_KEYWORD_DISCOVERY_INTERVAL_HOURS",
    "DEFAULT_TREND_SNAPSHOT_INTERVAL_MINUTES",
]
