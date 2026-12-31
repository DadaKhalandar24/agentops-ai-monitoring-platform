"""Tenant-aware API key authentication and role authorization."""
from dataclasses import dataclass
import hashlib
import secrets
import uuid
from datetime import datetime, timezone
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import get_db
from app.models.tenant import ApiCredential

DEFAULT_TENANT_ID = "00000000-0000-4000-8000-000000000001"
ROLE_LEVEL = {"viewer": 1, "operator": 2, "admin": 3}


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    role: str
    credential_id: str | None = None
    platform_admin: bool = False


def hash_api_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def authenticate(x_api_key: str | None = Header(default=None), db: Session = Depends(get_db)) -> Principal:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required")
    if secrets.compare_digest(x_api_key, settings.api_key):
        return Principal(DEFAULT_TENANT_ID, "admin", platform_admin=True)
    credential = db.scalar(select(ApiCredential).where(ApiCredential.key_hash == hash_api_key(x_api_key)))
    if credential is None or credential.revoked_at is not None:
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required")
    return Principal(credential.tenant_id, credential.role, credential.id)


def require_role(minimum: str):
    def dependency(principal: Principal = Depends(authenticate)) -> Principal:
        if ROLE_LEVEL.get(principal.role, 0) < ROLE_LEVEL[minimum]:
            raise HTTPException(status_code=403, detail=f"{minimum} role required")
        return principal
    return dependency


def issue_api_key() -> str:
    return "aops_" + secrets.token_urlsafe(32)


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
