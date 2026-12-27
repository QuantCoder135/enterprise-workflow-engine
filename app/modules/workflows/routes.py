"""Workflow template routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.workflows.schemas import (
    StagesReplace,
    TemplateCreate,
    TemplateRead,
    TemplateUpdate,
)
from app.modules.workflows.service import (
    InvalidStages,
    TemplateConflict,
    TemplateForbidden,
    TemplateNotFound,
    activate_template,
    create_template,
    get_template,
    list_templates,
    replace_stages,
    update_template,
)

router = APIRouter(prefix="/workflows/templates", tags=["workflow templates"])
Db = Annotated[Session, Depends(get_db)]


def translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, TemplateNotFound):
        return HTTPException(status_code=404, detail="Template or organization not found")
    if isinstance(exc, TemplateForbidden):
        return HTTPException(status_code=403, detail="Insufficient organization permissions")
    if isinstance(exc, TemplateConflict):
        return HTTPException(status_code=409, detail="Active templates are immutable")
    return HTTPException(status_code=422, detail="Stage positions must be sequential from 1")


@router.post("", response_model=TemplateRead, status_code=status.HTTP_201_CREATED)
def create(payload: TemplateCreate, user: CurrentUser, db: Db):
    try:
        return create_template(
            db, user, payload.organization_id, payload.name, payload.description, payload.stages
        )
    except (TemplateNotFound, TemplateForbidden, InvalidStages) as exc:
        raise translate_error(exc) from None


@router.get("", response_model=list[TemplateRead])
def listing(user: CurrentUser, db: Db):
    return list_templates(db, user)


@router.get("/{template_id}", response_model=TemplateRead)
def retrieve(template_id: uuid.UUID, user: CurrentUser, db: Db):
    try:
        return get_template(db, user, template_id)
    except TemplateNotFound as exc:
        raise translate_error(exc) from None


@router.patch("/{template_id}", response_model=TemplateRead)
def update(template_id: uuid.UUID, payload: TemplateUpdate, user: CurrentUser, db: Db):
    try:
        return update_template(db, user, template_id, payload.model_dump(exclude_unset=True))
    except (TemplateNotFound, TemplateForbidden, TemplateConflict) as exc:
        raise translate_error(exc) from None


@router.put("/{template_id}/stages", response_model=TemplateRead)
def configure_stages(template_id: uuid.UUID, payload: StagesReplace, user: CurrentUser, db: Db):
    try:
        return replace_stages(db, user, template_id, payload.stages)
    except (TemplateNotFound, TemplateForbidden, TemplateConflict, InvalidStages) as exc:
        raise translate_error(exc) from None


@router.post("/{template_id}/activate", response_model=TemplateRead)
def activate(template_id: uuid.UUID, user: CurrentUser, db: Db):
    try:
        return activate_template(db, user, template_id)
    except (TemplateNotFound, TemplateForbidden, TemplateConflict, InvalidStages) as exc:
        raise translate_error(exc) from None
