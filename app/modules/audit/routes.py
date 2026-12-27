"""Membership-scoped audit read endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from app.modules.audit.service import get_audit_log, list_audit_logs
from app.modules.auth.dependencies import CurrentUser, DbSession

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    created_at: datetime
    metadata_json: dict
    request_id: str | None


@router.get("", response_model=list[AuditRead])
def listing(
    user: CurrentUser,
    db: DbSession,
    organization_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=80),
    entity_type: str | None = Query(default=None, max_length=80),
    start: datetime | None = None,
    end: datetime | None = None,
):
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start must be before end")
    return list_audit_logs(
        db,
        user,
        organization_id=organization_id,
        action=action,
        entity_type=entity_type,
        start=start,
        end=end,
    )


@router.get("/{audit_id}", response_model=AuditRead)
def retrieve(audit_id: uuid.UUID, user: CurrentUser, db: DbSession):
    record = get_audit_log(db, user, audit_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Audit record not found")
    return record
