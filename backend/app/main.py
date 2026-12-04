import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.api.v1.router import api_router
import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.seed_presentation_demo import seed_presentation_demo
from app.db.session import SessionLocal, engine

settings = get_settings()
setup_logging(settings.DEBUG)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize application resources on startup."""
    logger.info("Starting %s (%s)", settings.APP_NAME, settings.ENVIRONMENT)
    if settings.DATABASE_URL.startswith("sqlite") and settings.ENVIRONMENT == "development":
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_presentation_demo(db)
        logger.info("Initialized local SQLite dev database and seeded presentation demo data.")
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Production Shift Handover and Issue Tracking Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Basic health and database connectivity check."""
    db_status = "unknown"
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db_status = "connected"
    except Exception as exc:
        logger.warning("Health check DB ping failed: %s", exc)
        db_status = "disconnected"
    return {"status": "ok", "database": db_status, "app": settings.APP_NAME}
