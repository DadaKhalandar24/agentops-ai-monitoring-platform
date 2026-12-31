from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.routes import create_trace
from app.db.session import get_db
from app.models.trace import Trace
from app.schemas.trace import TraceCreate
from app.services.otlp import OtlpPayloadError, parse_otlp_export
from app.services.security import require_role, Principal

router = APIRouter()


@router.post("/v1/traces")
def ingest_otlp_traces(payload: dict, background_tasks: BackgroundTasks,
                        principal: Principal = Depends(require_role("operator")), db: Session = Depends(get_db)):
    """Accept OTLP/HTTP JSON ExportTraceServiceRequest payloads."""
    try:
        records = parse_otlp_export(payload)
    except OtlpPayloadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for record in records:
        try:
            trace_payload = TraceCreate(**record)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail="OTLP span failed AgentOps validation") from exc
        existing = db.scalar(select(Trace.id).where(
            Trace.trace_id == trace_payload.trace_id, Trace.tenant_id == principal.tenant_id))
        if existing is not None:
            continue
        try:
            create_trace(trace_payload, background_tasks, principal, db)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
    return {}
