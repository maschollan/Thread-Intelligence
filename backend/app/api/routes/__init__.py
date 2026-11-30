"""API route aggregator."""

from fastapi import APIRouter

from app.api.routes.import_routes import router as import_router
from app.api.routes.post_routes import router as posts_router
from app.api.routes.dashboard_routes import router as dashboard_router
from app.api.routes.auth_routes import router as auth_router
from app.api.routes.keyword_routes import router as keyword_router

api_router = APIRouter()

api_router.include_router(import_router)
api_router.include_router(posts_router)
api_router.include_router(dashboard_router)
api_router.include_router(auth_router)
api_router.include_router(keyword_router)

# Health check is registered directly on the FastAPI app in main.py.
