from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes import api_router
from app.database.session import engine
from app.database.base import Base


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

    return application


app = create_application()
