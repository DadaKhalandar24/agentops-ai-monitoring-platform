import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings
from app.db.session import Base, engine
from app.middleware import RequestGuardMiddleware
from app.models.evaluation import Evaluation  # noqa: F401
from app.models.trace import Trace  # noqa: F401

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment.lower() == "production":
        if len(settings.api_key) < 32 or settings.api_key in {"change-me-in-production", "dev-only-change-me"}:
            raise RuntimeError("Production requires a unique API_KEY of at least 32 characters.")
        if "*" in settings.allowed_origins:
            raise RuntimeError("Wildcard CORS origins are not allowed in production.")
    logger.info("Initializing database schema")
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Agent execution observability and evaluation API",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)
app.add_middleware(
    RequestGuardMiddleware,
    max_request_bytes=settings.max_request_bytes,
    rate_limit_per_minute=settings.rate_limit_per_minute,
)


@app.get("/")
def root():
    return {"service": settings.app_name, "docs": "/docs", "health": "/api/v1/health"}


app.include_router(router, prefix="/api/v1")
