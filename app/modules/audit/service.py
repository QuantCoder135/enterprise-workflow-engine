"""Audit event creation and membership-scoped reads."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.request_context import request_id_var
from app.modules.audit.models import AuditLog
from app.modules.memberships.models import Membership
from app.modules.users.models import User

_SENSITIVE_KEYS = {"password", "password_hash", "token", "jwt", "secret", "authorization"}


def _safe_metadata(value):
    if isinstance(value, dict):
        return {
            str(key): _safe_metadata(item)
            for key, item in value.items()
            if str(key).lower() not in _SENSITIVE_KEYS
        }
    if isinstance(value, list):
        return [_safe_metadata(item) for item in value]
    return value


def record_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    organization_id: uuid.UUID | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    safe_metadata = _safe_metadata(metadata or {})
    event = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        organization_id=organization_id,
        metadata_json=safe_metadata,
        request_id=request_id_var.get(),
    )
    db.add(event)
    return event


def list_audit_logs(
    db: Session,
    actor: User,
    *,
    organization_id: uuid.UUID | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[AuditLog]:
    query = (
        select(AuditLog)
        .join(Membership, Membership.organization_id == AuditLog.organization_id)
        .where(Membership.user_id == actor.id)
    )
    if organization_id is not None:
        query = query.where(AuditLog.organization_id == organization_id)
    if action is not None:
        query = query.where(AuditLog.action == action)
    if entity_type is not None:
        query = query.where(AuditLog.entity_type == entity_type)
    if start is not None:
        query = query.where(AuditLog.created_at >= start)
    if end is not None:
        query = query.where(AuditLog.created_at <= end)
    return list(db.scalars(query.order_by(AuditLog.created_at.desc()).limit(200)).all())


def get_audit_log(db: Session, actor: User, audit_id: uuid.UUID) -> AuditLog | None:
    return db.scalar(
        select(AuditLog)
        .join(Membership, Membership.organization_id == AuditLog.organization_id)
        .where(AuditLog.id == audit_id, Membership.user_id == actor.id)
    )
