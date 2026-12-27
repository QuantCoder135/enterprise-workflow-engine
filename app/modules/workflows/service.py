"""Workflow template business rules and tenant-scoped queries."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.audit.service import record_event
from app.modules.memberships.models import Membership, OrganizationRole
from app.modules.users.models import User
from app.modules.workflows.models import TemplateStatus, WorkflowStage, WorkflowTemplate
from app.modules.workflows.schemas import StageInput

EDITOR_ROLES = (OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MANAGER)


class TemplateNotFound(Exception):
    pass


class TemplateForbidden(Exception):
    pass


class TemplateConflict(Exception):
    pass


class InvalidStages(Exception):
    pass


def _check_positions(stages: list[StageInput]) -> None:
    positions = [stage.position for stage in stages]
    if sorted(positions) != list(range(1, len(stages) + 1)):
        raise InvalidStages


def _get_accessible_template(
    db: Session, actor: User, template_id: uuid.UUID
) -> tuple[WorkflowTemplate, Membership]:
    row = db.execute(
        select(WorkflowTemplate, Membership)
        .join(Membership, Membership.organization_id == WorkflowTemplate.organization_id)
        .where(WorkflowTemplate.id == template_id, Membership.user_id == actor.id)
        .options(selectinload(WorkflowTemplate.stages))
    ).first()
    if row is None:
        raise TemplateNotFound
    return row


def create_template(
    db: Session,
    actor: User,
    organization_id: uuid.UUID,
    name: str,
    description: str | None,
    stages: list[StageInput],
) -> WorkflowTemplate:
    _check_positions(stages)
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == organization_id, Membership.user_id == actor.id
        )
    )
    if membership is None:
        raise TemplateNotFound
    if membership.role not in EDITOR_ROLES:
        raise TemplateForbidden
    template = WorkflowTemplate(
        organization_id=organization_id,
        name=name.strip(),
        description=description,
        created_by=actor.id,
        stages=[WorkflowStage(**stage.model_dump()) for stage in stages],
    )
    db.add(template)
    db.flush()
    record_event(
        db,
        action="workflow_template.created",
        entity_type="workflow_template",
        entity_id=template.id,
        organization_id=organization_id,
        actor_id=actor.id,
        metadata={"name": template.name, "stage_count": len(stages)},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(template)
    return template


def list_templates(db: Session, actor: User) -> list[WorkflowTemplate]:
    return list(
        db.scalars(
            select(WorkflowTemplate)
            .join(Membership, Membership.organization_id == WorkflowTemplate.organization_id)
            .where(Membership.user_id == actor.id)
            .options(selectinload(WorkflowTemplate.stages))
            .order_by(WorkflowTemplate.created_at)
        )
        .unique()
        .all()
    )


def get_template(db: Session, actor: User, template_id: uuid.UUID) -> WorkflowTemplate:
    template, _membership = _get_accessible_template(db, actor, template_id)
    return template


def _editor_template(db: Session, actor: User, template_id: uuid.UUID) -> WorkflowTemplate:
    template, membership = _get_accessible_template(db, actor, template_id)
    if membership.role not in EDITOR_ROLES:
        raise TemplateForbidden
    if template.status == TemplateStatus.ACTIVE:
        raise TemplateConflict
    return template


def update_template(
    db: Session, actor: User, template_id: uuid.UUID, values: dict
) -> WorkflowTemplate:
    template = _editor_template(db, actor, template_id)
    for key, value in values.items():
        setattr(template, key, value.strip() if key == "name" and value else value)
    record_event(
        db,
        action="workflow_template.updated",
        entity_type="workflow_template",
        entity_id=template.id,
        organization_id=template.organization_id,
        actor_id=actor.id,
        metadata={"fields": sorted(values)},
    )
    db.commit()
    db.refresh(template)
    return template


def replace_stages(
    db: Session, actor: User, template_id: uuid.UUID, stages: list[StageInput]
) -> WorkflowTemplate:
    _check_positions(stages)
    template = _editor_template(db, actor, template_id)
    template.stages.clear()
    template.stages.extend(WorkflowStage(**stage.model_dump()) for stage in stages)
    record_event(
        db,
        action="workflow_template.stages_replaced",
        entity_type="workflow_template",
        entity_id=template.id,
        organization_id=template.organization_id,
        actor_id=actor.id,
        metadata={"stage_count": len(stages)},
    )
    db.commit()
    db.refresh(template)
    return template


def activate_template(db: Session, actor: User, template_id: uuid.UUID) -> WorkflowTemplate:
    template = _editor_template(db, actor, template_id)
    if not template.stages:
        raise InvalidStages
    template.status = TemplateStatus.ACTIVE
    record_event(
        db,
        action="workflow_template.activated",
        entity_type="workflow_template",
        entity_id=template.id,
        organization_id=template.organization_id,
        actor_id=actor.id,
    )
    db.commit()
    db.refresh(template)
    return template
