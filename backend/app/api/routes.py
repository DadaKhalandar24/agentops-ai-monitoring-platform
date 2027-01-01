import hashlib
import hmac
import json
import logging
import time
import uuid

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import delete, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.trace import Trace
from app.schemas.trace import EvaluationRead, TraceCreate, TraceRead
from app.services.evaluators import evaluate_trace
from app.services.events import event_hub
from app.services.security import authenticate, require_role, Principal

router = APIRouter()
require_api_key = authenticate
logger = logging.getLogger(__name__)


def _deliver_alert(url: str, event: dict, secret: str | None = None) -> None:
    """Deliver a signed alert with bounded retries; ingestion never depends on delivery."""
    payload = json.dumps(event, separators=(",", ":"), default=str).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-AgentOps-Event-ID": str(event.get("event_id", "")),
    }
    if secret:
        timestamp = str(int(time.time()))
        signed_message = timestamp.encode("ascii") + b"." + payload
        signature = hmac.new(secret.encode("utf-8"), signed_message, hashlib.sha256).hexdigest()
        headers["X-AgentOps-Timestamp"] = timestamp
        headers["X-AgentOps-Signature"] = f"sha256={signature}"

    for attempt in range(3):
        try:
            response = httpx.post(url, content=payload, headers=headers, timeout=3.0)
            response.raise_for_status()
            return
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status != 429 and status < 500:
                logger.error("AgentOps webhook rejected alert with HTTP %s", status)
                return
            failure: Exception = exc
        except httpx.RequestError as exc:
            failure = exc

        if attempt < 2:
            time.sleep(0.25 * (2**attempt))
        else:
            logger.error("AgentOps webhook delivery failed after 3 attempts: %s", failure)


@router.get("/health")
def health():
    return {"status": "ok", "service": "agentops-api", "version": "0.3.0"}


@router.post("/traces", response_model=TraceRead, status_code=201)
def create_trace(payload: TraceCreate, background_tasks: BackgroundTasks,
                 principal: Principal = Depends(require_role("operator")), db: Session = Depends(get_db)):
    if db.scalar(select(Trace.id).where(Trace.trace_id == payload.trace_id,
                                        Trace.tenant_id == principal.tenant_id)):
        raise HTTPException(status_code=409, detail="Trace trace_id already exists")
    storage_id = (str(uuid.uuid5(uuid.NAMESPACE_URL, f"agentops:{principal.tenant_id}:{payload.id}"))
                  if payload.id else str(uuid.uuid4()))
    data = payload.model_dump(exclude={"id", "metadata"})
    trace = Trace(id=storage_id, tenant_id=principal.tenant_id, **data, metadata_json=payload.metadata)
    try:
        db.add(trace)
        db.commit()
        db.refresh(trace)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Trace id or trace_id already exists") from exc
    event = {"type": "trace.created", "tenant_id": principal.tenant_id,
             "trace_id": trace.trace_id, "agent_name": trace.agent_name, "status": trace.status}
    event_hub.publish(principal.tenant_id, event)
    reasons = []
    if trace.status == "failed":
        reasons.append("execution_failed")
    if settings.alert_latency_ms is not None and trace.duration_ms >= settings.alert_latency_ms:
        reasons.append("latency_threshold")
    if settings.alert_cost_usd is not None and trace.cost_usd >= settings.alert_cost_usd:
        reasons.append("cost_threshold")
    if reasons:
        alert = {**event, "type": "trace.alert", "event_id": str(uuid.uuid4()),
                 "reasons": reasons, "error": trace.error,
                 "duration_ms": trace.duration_ms, "cost_usd": trace.cost_usd}
        event_hub.publish(principal.tenant_id, alert)
        if settings.alert_webhook_url:
            background_tasks.add_task(
                _deliver_alert, settings.alert_webhook_url, alert, settings.alert_webhook_secret
            )
    return trace


@router.get("/traces", response_model=list[TraceRead])
def list_traces(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
                agent_name: str | None = Query(default=None, min_length=1, max_length=120),
                status: str | None = Query(default=None, pattern="^(completed|failed|running)$"),
                principal: Principal = Depends(require_api_key), db: Session = Depends(get_db)):
    stmt = select(Trace).where(Trace.tenant_id == principal.tenant_id).order_by(
        desc(Trace.created_at), desc(Trace.id)).limit(limit).offset(offset)
    if agent_name:
        stmt = stmt.where(Trace.agent_name == agent_name)
    if status:
        stmt = stmt.where(Trace.status == status)
    return list(db.scalars(stmt))


def _get_trace_by_external_id(db: Session, trace_id: str, tenant_id: str) -> Trace:
    trace = db.scalar(select(Trace).where(Trace.trace_id == trace_id, Trace.tenant_id == tenant_id))
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace


@router.get("/traces/{trace_id}", response_model=TraceRead)
def get_trace(trace_id: str, principal: Principal = Depends(require_api_key), db: Session = Depends(get_db)):
    return _get_trace_by_external_id(db, trace_id, principal.tenant_id)


@router.post("/traces/{trace_id}/evaluate", response_model=list[EvaluationRead])
def run_evaluations(trace_id: str, principal: Principal = Depends(require_role("operator")), db: Session = Depends(get_db)):
    trace = _get_trace_by_external_id(db, trace_id, principal.tenant_id)
    results = evaluate_trace(trace)
    try:
        db.execute(delete(Evaluation).where(Evaluation.trace_id == trace.id, Evaluation.evaluator != "llm_judge"))
        for result in results:
            db.add(Evaluation(trace_id=trace.id, evaluator=result.evaluator, score=result.score,
                              passed=result.passed, explanation=result.explanation))
        db.commit()
    except IntegrityError:
        db.rollback()
    stored_results = db.scalars(select(Evaluation).where(Evaluation.trace_id == trace.id).order_by(Evaluation.evaluator))
    return [EvaluationRead(id=item.id, trace_id=trace.trace_id, evaluator=item.evaluator,
                           score=item.score, passed=item.passed, explanation=item.explanation,
                           created_at=item.created_at) for item in stored_results]


@router.get("/metrics")
def metrics(principal: Principal = Depends(require_api_key), db: Session = Depends(get_db)):
    scoped = Trace.tenant_id == principal.tenant_id
    total = db.scalar(select(func.count()).select_from(Trace).where(scoped)) or 0
    failed = db.scalar(select(func.count()).select_from(Trace).where(scoped, Trace.status == "failed")) or 0
    successful = db.scalar(select(func.count()).select_from(Trace).where(scoped, Trace.status == "completed")) or 0
    avg_latency = db.scalar(select(func.avg(Trace.duration_ms)).where(scoped)) or 0.0
    total_cost = db.scalar(select(func.sum(Trace.cost_usd)).where(scoped)) or 0.0
    total_tokens = db.scalar(select(func.sum(Trace.tokens_in + Trace.tokens_out)).where(scoped)) or 0
    rows = db.execute(select(Trace.agent_name, func.count()).where(scoped).group_by(Trace.agent_name).order_by(Trace.agent_name)).all()
    return {"total_traces": total, "failed_traces": failed,
            "success_rate": round(successful / total, 4) if total else 0,
            "avg_latency_ms": round(float(avg_latency), 2), "total_cost_usd": round(float(total_cost), 6),
            "total_tokens": int(total_tokens), "agents": {name: count for name, count in rows}}
