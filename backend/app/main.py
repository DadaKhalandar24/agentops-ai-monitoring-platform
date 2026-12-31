import logging
from contextlib import asynccontextmanager
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.otlp import router as otlp_router
from app.api.routes import router
from app.api.advanced import router as advanced_router
from app.core.config import settings
from app.middleware import RequestGuardMiddleware
from app.models.evaluation import Evaluation  # noqa: F401
from app.models.trace import Trace  # noqa: F401
from app.models.tenant import Tenant, ApiCredential  # noqa: F401

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment.lower() == "production":
        if len(settings.api_key) < 32 or settings.api_key in {"change-me-in-production", "dev-only-change-me"}:
            raise RuntimeError("Production requires a unique API_KEY of at least 32 characters.")
        if "*" in settings.allowed_origins:
            raise RuntimeError("Wildcard CORS origins are not allowed in production.")
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "migrations"))
    logger.info("Applying database migrations")
    command.upgrade(alembic_config, "head")
    yield


app = FastAPI(title=settings.app_name, version="0.3.0",
              description="Multi-tenant AI agent observability and evaluation API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-API-Key"])
app.add_middleware(RequestGuardMiddleware, max_request_bytes=settings.max_request_bytes,
                   rate_limit_per_minute=settings.rate_limit_per_minute)


@app.get("/")
def root():
    return {"service": settings.app_name, "docs": "/docs", "health": "/api/v1/health"}


app.include_router(router, prefix="/api/v1")
app.include_router(advanced_router, prefix="/api/v1")
app.include_router(otlp_router)
