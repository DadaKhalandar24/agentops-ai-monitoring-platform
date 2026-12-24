import secrets
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import delete, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.trace import Trace
from app.schemas.trace import EvaluationRead, TraceCreate, TraceRead
from app.services.evaluators import evaluate_trace

router = APIRouter()


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required")


@router.get("/health")
def health():
    return {"status": "ok", "service": "agentops-api", "version": "0.2.0"}


@router.post("/traces", response_model=TraceRead, status_code=201,
             dependencies=[Depends(require_api_key)])
def create_trace(payload: TraceCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Trace.id).where(Trace.trace_id == payload.trace_id)):
        raise HTTPException(status_code=409, detail="Trace trace_id already exists")
    storage_id = payload.id or str(uuid.uuid4())
    data = payload.model_dump(exclude={"id", "metadata"})
    trace = Trace(id=storage_id, **data, metadata_json=payload.metadata)
    try:
        db.add(trace)
        db.commit()
        db.refresh(trace)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Trace id or trace_id already exists") from exc
    return trace


@router.get("/traces", response_model=list[TraceRead], dependencies=[Depends(require_api_key)])
def list_traces(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    agent_name: str | None = Query(default=None, min_length=1, max_length=120),
    status: str | None = Query(default=None, pattern="^(completed|failed|running)$"),
    db: Session = Depends(get_db),
):
    stmt = select(Trace).order_by(desc(Trace.created_at), desc(Trace.id)).limit(limit).offset(offset)
    if agent_name:
        stmt = stmt.where(Trace.agent_name == agent_name)
    if status:
        stmt = stmt.where(Trace.status == status)
    return list(db.scalars(stmt))


def _get_trace_by_external_id(db: Session, trace_id: str) -> Trace:
    trace = db.scalar(select(Trace).where(Trace.trace_id == trace_id))
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace


@router.get("/traces/{trace_id}", response_model=TraceRead, dependencies=[Depends(require_api_key)])
def get_trace(trace_id: str, db: Session = Depends(get_db)):
    return _get_trace_by_external_id(db, trace_id)


@router.post("/traces/{trace_id}/evaluate", response_model=list[EvaluationRead],
             dependencies=[Depends(require_api_key)])
def run_evaluations(trace_id: str, db: Session = Depends(get_db)):
    trace = _get_trace_by_external_id(db, trace_id)
    results = evaluate_trace(trace)
    try:
        # Evaluation is idempotent: each trace has one current result per evaluator.
        db.execute(delete(Evaluation).where(Evaluation.trace_id == trace.id))
        for result in results:
            db.add(Evaluation(
                trace_id=trace.id,
                evaluator=result.evaluator,
                score=result.score,
                passed=result.passed,
                explanation=result.explanation,
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent evaluation may have won the unique-key race; return its results.
    stored_results = db.scalars(
        select(Evaluation)
        .where(Evaluation.trace_id == trace.id)
        .order_by(Evaluation.evaluator)
    )
    return [
        EvaluationRead(
            id=item.id,
            trace_id=trace.trace_id,
            evaluator=item.evaluator,
            score=item.score,
            passed=item.passed,
            explanation=item.explanation,
            created_at=item.created_at,
        )
        for item in stored_results
    ]


@router.get("/metrics", dependencies=[Depends(require_api_key)])
def metrics(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(Trace)) or 0
    failed = db.scalar(select(func.count()).select_from(Trace).where(Trace.status == "failed")) or 0
    successful = db.scalar(select(func.count()).select_from(Trace).where(Trace.status == "completed")) or 0
    avg_latency = db.scalar(select(func.avg(Trace.duration_ms))) or 0.0
    total_cost = db.scalar(select(func.sum(Trace.cost_usd))) or 0.0
    total_tokens = db.scalar(select(func.sum(Trace.tokens_in + Trace.tokens_out))) or 0
    rows = db.execute(
        select(Trace.agent_name, func.count()).group_by(Trace.agent_name).order_by(Trace.agent_name)
    ).all()
    return {
        "total_traces": total,
        "failed_traces": failed,
        "success_rate": round(successful / total, 4) if total else 0,
        "avg_latency_ms": round(float(avg_latency), 2),
        "total_cost_usd": round(float(total_cost), 6),
        "total_tokens": int(total_tokens),
        "agents": {name: count for name, count in rows},
    }
