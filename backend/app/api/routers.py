"""
API router aggregator — all routers are registered here and mounted on the main app.
"""

from fastapi import APIRouter

from app.api.routes.admin import router as admin_router
from app.api.routes.admin_reports import router as admin_reports_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.upload import router as upload_router
from app.api.routes.voice import router as voice_router

api_router = APIRouter(prefix="/api")

api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(chat_router, prefix="/chat", tags=["Chat"])
api_router.include_router(upload_router, prefix="/upload", tags=["Upload"])
api_router.include_router(admin_router, prefix="/admin", tags=["Admin"])
api_router.include_router(admin_reports_router)
api_router.include_router(voice_router, prefix="/voice", tags=["Voice"])
