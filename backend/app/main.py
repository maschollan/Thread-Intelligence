import logging
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

logger = logging.getLogger(__name__)

# Prevent HTTP client logs from leaking access_token query parameters.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

from app.core.config import settings
from app.api.routes import api_router
from app.database.session import engine
from app.scheduler import scheduler_service

_BACKEND_DIR = Path(__file__).resolve().parent.parent


def get_schema_revision() -> str | None:
    """Return the Alembic revision stored in the database, if available."""
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).fetchone()
            return str(row[0]) if row and row[0] else None
    except Exception as exc:  # pragma: no cover - diagnostic path
        logger.debug("Unable to read alembic_version: %s", exc)
        return None


def get_head_revision() -> str | None:
    """Return the latest migration revision from the Alembic scripts."""
    config = Config(str(_BACKEND_DIR / "migrations" / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


def verify_database_schema() -> None:
    """Fail fast when the database is missing or behind the migration head."""
    if not settings.VERIFY_DATABASE_SCHEMA:
        logger.warning("Database schema verification is disabled.")
        return

    current = get_schema_revision()
    head = get_head_revision()

    if not head:
        raise RuntimeError(
            "Tidak ada file migrasi Alembic. Jalankan migrasi terlebih dahulu."
        )
    if not current:
        raise RuntimeError(
            "Database belum dimigrasi (alembic_version kosong). "
            "Jalankan: python -m alembic -c migrations/alembic.ini upgrade head"
        )
    if current != head:
        raise RuntimeError(
            f"Versi database {current} tidak sama dengan head migrasi {head}. "
            "Jalankan: python -m alembic -c migrations/alembic.ini upgrade head"
        )

    logger.info("Database schema is at migration head: %s", current)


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
        schema_revision = get_schema_revision()
        return {
            "status": "healthy" if schema_revision else "degraded",
            "service": "threads-intelligence-backend",
            "version": "1.0.0",
            "database": "sqlite",
            "schema_version": schema_revision or "unknown",
        }

    @application.on_event("startup")
    def on_startup():
        verify_database_schema()

        # Initialize and start APScheduler (Phase 10).
        # Scheduler configuration persists across restarts via SQLAlchemyJobStore.
        scheduler_service.start()
        scheduler_service.recover_unfinished_jobs()

        # Token refresh is independent of automation: the OAuth credential must
        # stay alive even when scheduled gathering is disabled.
        if scheduler_service.started:
            from app.scheduler.token_refresh import (
                TOKEN_REFRESH_JOB_ID,
                refresh_threads_token_if_needed,
            )

            scheduler_service.add_cron_job(
                refresh_threads_token_if_needed,
                id=TOKEN_REFRESH_JOB_ID,
                hour=3,
                minute=0,
            )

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
