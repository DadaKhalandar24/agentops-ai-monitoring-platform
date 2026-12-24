import logging
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.db.session import Base, engine
from app.models.trace import Trace  # noqa: F401
from app.models.evaluation import Evaluation  # noqa: F401
from app.api.routes import router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
Base.metadata.create_all(bind=engine)
app = FastAPI(title=settings.app_name, version="0.1.0", description="Agent execution observability and evaluation API")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=False, allow_methods=["GET","POST"], allow_headers=["Content-Type","X-API-Key"])
app.include_router(router, prefix="/api/v1")
_rate_limit_events: dict[str, deque[float]] = defaultdict(deque)
_rate_limit_lock = Lock()

@app.middleware("http")
async def enforce_request_size(request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > settings.max_request_bytes:
        return JSONResponse(status_code=413, content={"detail":"Request body too large"})
    if request.url.path != "/api/v1/health" and request.url.path.startswith("/api/v1/"):
        ip = request.client.host if request.client else "unknown"; now = time.monotonic()
        with _rate_limit_lock:
            events = _rate_limit_events[ip]
            while events and now-events[0] >= 60: events.popleft()
            if len(events) >= settings.rate_limit_per_minute:
                return JSONResponse(status_code=429, content={"detail":"Rate limit exceeded"}, headers={"Retry-After":"60"})
            events.append(now)
    return await call_next(request)

@app.get("/")
def root(): return {"service":"AgentOps","docs":"/docs","health":"/api/v1/health"}
