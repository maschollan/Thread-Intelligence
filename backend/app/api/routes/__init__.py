"""API route aggregator."""

from fastapi import APIRouter

from app.api.routes.import_routes import router as import_router
from app.api.routes.post_routes import router as posts_router
from app.api.routes.dashboard_routes import router as dashboard_router
from app.api.routes.auth_routes import router as auth_router
from app.api.routes.keyword_routes import router as keyword_router
from app.api.routes.relationship_routes import router as relationship_router
from app.api.routes.trend_routes import router as trend_router
from app.api.routes.summary_routes import router as summary_router
from app.api.routes.gathering_routes import router as gathering_router
from app.api.routes.automation_routes import router as automation_router

api_router = APIRouter()

api_router.include_router(import_router)
api_router.include_router(posts_router)
api_router.include_router(dashboard_router)
api_router.include_router(auth_router)
api_router.include_router(keyword_router)
api_router.include_router(relationship_router)
api_router.include_router(trend_router)
api_router.include_router(summary_router)
api_router.include_router(gathering_router)
api_router.include_router(automation_router)

# Health check is registered directly on the FastAPI app in main.py.
