"""Advanced evaluation, tenant administration, and live telemetry endpoints."""
from datetime import datetime, timezone
import json
import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.tenant import Tenant, ApiCredential
from app.models.trace import Trace
from app.services.events import event_hub
from app.services.llm_judge import judge_output
from app.services.security import authenticate, require_role, issue_api_key, hash_api_key, new_id, Principal

router = APIRouter()


class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class CredentialCreate(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    role: str = Field(pattern="^(viewer|operator|admin)$")


class JudgeRequest(BaseModel):
    input_data: dict = Field(default_factory=dict)
    output_data: dict = Field(default_factory=dict)
    expected_reference: str | None = Field(default=None, max_length=8000)


@router.post("/admin/tenants", status_code=201)
def create_tenant(payload: TenantCreate, principal: Principal = Depends(require_role("admin")),
                  db: Session = Depends(get_db)):
    if not principal.platform_admin:
        raise HTTPException(status_code=403, detail="Platform administrator credential required")
    if db.scalar(select(Tenant.id).where(Tenant.name == payload.name)):
        raise HTTPException(status_code=409, detail="Tenant name already exists")
    tenant = Tenant(id=new_id(), name=payload.name)
    db.add(tenant)
    db.commit()
    return {"tenant_id": tenant.id, "name": tenant.name}


@router.post("/admin/tenants/{tenant_id}/credentials", status_code=201)
def create_credential(tenant_id: str, payload: CredentialCreate,
                      principal: Principal = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if not principal.platform_admin and principal.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Cannot administer another tenant")
    if db.get(Tenant, tenant_id) is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    raw = issue_api_key()
    item = ApiCredential(id=new_id(), tenant_id=tenant_id, key_hash=hash_api_key(raw),
                         role=payload.role, label=payload.label)
    db.add(item)
    db.commit()
    return {"credential_id": item.id, "api_key": raw, "role": item.role,
            "warning": "Store this key securely; it cannot be retrieved again."}


@router.delete("/admin/credentials/{credential_id}", status_code=204)
def revoke_credential(credential_id: str, principal: Principal = Depends(require_role("admin")),
                      db: Session = Depends(get_db)):
    item = db.get(ApiCredential, credential_id)
    if item is None or (not principal.platform_admin and item.tenant_id != principal.tenant_id):
        raise HTTPException(status_code=404, detail="Credential not found")
    item.revoked_at = datetime.now(timezone.utc)
    db.commit()


@router.post("/traces/{trace_id}/judge")
async def judge_trace(trace_id: str, payload: JudgeRequest,
                      principal: Principal = Depends(require_role("operator")), db: Session = Depends(get_db)):
    trace = db.scalar(select(Trace).where(Trace.trace_id == trace_id, Trace.tenant_id == principal.tenant_id))
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    try:
        result = await judge_output(payload.input_data or trace.input_data,
                                    payload.output_data or trace.output_data, payload.expected_reference)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="Judge provider returned an invalid response") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Judge provider request failed") from exc
    explanation = json.dumps({"model": result.model, "rationale": result.rationale,
                              "rubric": result.rubric}, separators=(",", ":"))
    db.execute(delete(Evaluation).where(Evaluation.trace_id == trace.id, Evaluation.evaluator == "llm_judge"))
    db.add(Evaluation(trace_id=trace.id, evaluator="llm_judge", score=result.score,
                      passed=result.passed, explanation=explanation))
    db.commit()
    return {"evaluator": "llm_judge", "model": result.model, "score": result.score,
            "passed": result.passed, "rationale": result.rationale, "rubric": result.rubric}


@router.get("/events")
async def stream_events(principal: Principal = Depends(authenticate)):
    async def stream():
        async for event in event_hub.subscribe(principal.tenant_id):
            if not event:
                yield ": keepalive\n\n"
            else:
                yield f"event: telemetry\ndata: {event}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
