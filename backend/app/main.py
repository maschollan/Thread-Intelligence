from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.api.routes import api_router
from app.database.session import engine
from app.database.base import Base
from app.scheduler import scheduler_service


def create_application() -> FastAPI:
    application = FastAPI(
        title="Threads Local Social Listening & Trend Intelligence",
        description="Local-first Threads social listening dashboard (Phase 1: Foundation)",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/api/v1/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix="/api/v1")

    @application.get("/health", tags=["Health"])
    async def health_check():
        return {
            "status": "healthy",
            "service": "threads-intelligence-backend",
            "version": "1.0.0",
            "database": "sqlite",
        }

    @application.on_event("startup")
    def on_startup():
        # Ensure base tables are creatable. Alembic manages schema migrations.
        Base.metadata.create_all(bind=engine)

        # Initialize and start APScheduler (Phase 10).
        # Scheduler configuration persists across restarts via SQLAlchemyJobStore.
        scheduler_service.start()
        scheduler_service.recover_unfinished_jobs()

        # Restore enabled jobs from settings.
        if scheduler_service.started and scheduler_service.scheduler:
            from app.scheduler.jobs import (
                job_gathering,
                job_keyword_discovery,
                job_keyword_expansion,
                job_relationship_analysis,
                job_trend_analysis_24h,
                job_summary_generation,
            )
            from app.api.dependencies import get_db_session

            db = next(get_db_session())
            try:
                from app.models.setting import Setting

                interval = db.query(Setting).filter(
                    Setting.setting_key == "gathering_interval_minutes"
                ).first()
                interval_minutes = int(interval.setting_value) if interval else 60

                automation_enabled = db.query(Setting).filter(
                    Setting.setting_key == "automation_enabled"
                ).first()
                enabled = (
                    automation_enabled.setting_value.lower() == "true"
                    if automation_enabled
                    else False
                )

                if enabled:
                    scheduler_service.add_interval_job(
                        job_gathering,
                        id="gathering_job",
                        minutes=interval_minutes,
                    )
                    scheduler_service.add_interval_job(
                        job_keyword_discovery,
                        id="keyword_discovery_job",
                        minutes=6 * 60,  # 6 hours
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
                    logger.info("Automation enabled: scheduled jobs restored.")
                else:
                    logger.info("Automation disabled: no scheduled jobs restored.")
            finally:
                db.close()

    @application.on_event("shutdown")
    def on_shutdown():
        scheduler_service.shutdown()

    return application


app = create_application()
