"""Workflow instance routes."""

import uuid

from fastapi import APIRouter, HTTPException, status

from app.modules.auth.dependencies import CurrentUser, DbSession
from app.modules.workflows.execution_schemas import InstanceCreate, InstanceRead, InstanceUpdate
from app.modules.workflows.execution_service import (
    InstanceConflict,
    InstanceForbidden,
    InstanceNotFound,
    create_instance,
    get_instance,
    list_instances,
    submit_instance,
    update_instance,
)

router = APIRouter(prefix="/workflows/instances", tags=["workflow instances"])


def raise_http(exc: Exception) -> HTTPException:
    if isinstance(exc, InstanceNotFound):
        return HTTPException(status_code=404, detail="Workflow instance or template not found")
    if isinstance(exc, InstanceForbidden):
        return HTTPException(status_code=403, detail="Insufficient permissions")
    return HTTPException(status_code=409, detail="Invalid workflow instance state")


@router.post("", response_model=InstanceRead, status_code=status.HTTP_201_CREATED)
def create(payload: InstanceCreate, user: CurrentUser, db: DbSession):
    try:
        return create_instance(
            db,
            user,
            payload.organization_id,
            payload.template_id,
            payload.title,
            payload.description,
            payload.request_data,
        )
    except (InstanceNotFound, InstanceForbidden, InstanceConflict) as exc:
        raise raise_http(exc) from None


@router.get("", response_model=list[InstanceRead])
def listing(user: CurrentUser, db: DbSession):
    return list_instances(db, user)


@router.get("/{instance_id}", response_model=InstanceRead)
def retrieve(instance_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return get_instance(db, user, instance_id)
    except InstanceNotFound as exc:
        raise raise_http(exc) from None


@router.patch("/{instance_id}", response_model=InstanceRead)
def update(instance_id: uuid.UUID, payload: InstanceUpdate, user: CurrentUser, db: DbSession):
    try:
        return update_instance(db, user, instance_id, payload.model_dump(exclude_unset=True))
    except (InstanceNotFound, InstanceForbidden, InstanceConflict) as exc:
        raise raise_http(exc) from None


@router.post("/{instance_id}/submit", response_model=InstanceRead)
def submit(instance_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return submit_instance(db, user, instance_id)
    except (InstanceNotFound, InstanceForbidden, InstanceConflict) as exc:
        raise raise_http(exc) from None
