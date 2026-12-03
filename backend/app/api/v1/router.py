from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.duplicates import router as duplicates_router
from app.api.v1.handovers import router as handovers_router
from app.api.v1.issues import router as issues_router
from app.api.v1.settings import router as settings_router
from app.api.v1.shifts import router as shifts_router
from app.api.v1.uploads import router as uploads_router
from app.api.v1.users import router as users_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(shifts_router)
api_router.include_router(handovers_router)
api_router.include_router(uploads_router)
api_router.include_router(issues_router)
api_router.include_router(duplicates_router)
api_router.include_router(settings_router)
api_router.include_router(analytics_router)
