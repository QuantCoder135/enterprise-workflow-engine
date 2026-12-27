"""Workflow execution services with tenant-scoped access and atomic submission."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.audit.service import record_event
from app.modules.memberships.models import Membership, OrganizationRole
from app.modules.users.models import User
from app.modules.workflows.models import (
    ApprovalTask,
    TemplateStatus,
    WorkflowInstance,
    WorkflowInstanceStatus,
    WorkflowTemplate,
)

ADMIN_ROLES = (OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MANAGER)


class InstanceNotFound(Exception):
    pass


class InstanceForbidden(Exception):
    pass


class InstanceConflict(Exception):
    pass


def _instance_query(actor: User, instance_id: uuid.UUID):
    return (
        select(WorkflowInstance)
        .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
        .where(WorkflowInstance.id == instance_id, Membership.user_id == actor.id)
        .options(selectinload(WorkflowInstance.tasks))
    )


def create_instance(
    db: Session,
    actor: User,
    organization_id: uuid.UUID,
    template_id: uuid.UUID,
    title: str,
    description: str | None,
    request_data: dict,
) -> WorkflowInstance:
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == organization_id, Membership.user_id == actor.id
        )
    )
    if membership is None:
        raise InstanceNotFound
    template = db.scalar(
        select(WorkflowTemplate)
        .where(
            WorkflowTemplate.id == template_id,
            WorkflowTemplate.organization_id == organization_id,
            WorkflowTemplate.status == TemplateStatus.ACTIVE,
        )
        .with_for_update()
    )
    if template is None:
        raise InstanceNotFound
    instance = WorkflowInstance(
        organization_id=organization_id,
        template_id=template_id,
        created_by=actor.id,
        title=title.strip(),
        description=description,
        request_data=request_data,
        status=WorkflowInstanceStatus.DRAFT,
    )
    db.add(instance)
    db.flush()
    record_event(
        db,
        action="workflow_instance.created",
        entity_type="workflow_instance",
        entity_id=instance.id,
        organization_id=organization_id,
        actor_id=actor.id,
        metadata={"template_id": str(template_id)},
    )
    db.commit()
    db.refresh(instance)
    return instance


def list_instances(db: Session, actor: User) -> list[WorkflowInstance]:
    return list(
        db.scalars(
            select(WorkflowInstance)
            .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
            .where(Membership.user_id == actor.id)
            .options(selectinload(WorkflowInstance.tasks))
            .order_by(WorkflowInstance.created_at)
        )
        .unique()
        .all()
    )


def get_instance(db: Session, actor: User, instance_id: uuid.UUID) -> WorkflowInstance:
    instance = db.scalars(_instance_query(actor, instance_id)).unique().first()
    if instance is None:
        raise InstanceNotFound
    return instance


def _editable_instance(
    db: Session, actor: User, instance_id: uuid.UUID
) -> tuple[WorkflowInstance, Membership]:
    result = db.execute(
        select(WorkflowInstance, Membership)
        .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
        .where(WorkflowInstance.id == instance_id, Membership.user_id == actor.id)
        .with_for_update()
    ).first()
    if result is None:
        raise InstanceNotFound
    instance, membership = result
    if instance.created_by != actor.id and membership.role not in ADMIN_ROLES:
        raise InstanceForbidden
    if instance.status not in (
        WorkflowInstanceStatus.DRAFT,
        WorkflowInstanceStatus.CHANGES_REQUESTED,
    ):
        raise InstanceConflict
    return instance, membership


def update_instance(
    db: Session, actor: User, instance_id: uuid.UUID, values: dict
) -> WorkflowInstance:
    instance, _membership = _editable_instance(db, actor, instance_id)
    for key, value in values.items():
        setattr(instance, key, value.strip() if key == "title" and value else value)
    db.commit()
    db.refresh(instance)
    return instance


def submit_instance(db: Session, actor: User, instance_id: uuid.UUID) -> WorkflowInstance:
    instance, _membership = _editable_instance(db, actor, instance_id)
    if instance.status not in (
        WorkflowInstanceStatus.DRAFT,
        WorkflowInstanceStatus.CHANGES_REQUESTED,
    ):
        raise InstanceConflict
    template = db.scalar(
        select(WorkflowTemplate)
        .where(
            WorkflowTemplate.id == instance.template_id,
            WorkflowTemplate.organization_id == instance.organization_id,
            WorkflowTemplate.status == TemplateStatus.ACTIVE,
        )
        .options(selectinload(WorkflowTemplate.stages))
        .with_for_update()
    )
    if template is None or not template.stages:
        raise InstanceConflict
    stage_position = instance.current_stage_position
    if instance.status == WorkflowInstanceStatus.DRAFT:
        stage_position = min(template.stages, key=lambda stage: stage.position).position
    current_stage = next(
        (stage for stage in template.stages if stage.position == stage_position), None
    )
    if current_stage is None:
        raise InstanceConflict
    instance.current_stage_position = current_stage.position
    resubmission = instance.status == WorkflowInstanceStatus.CHANGES_REQUESTED
    instance.status = WorkflowInstanceStatus.PENDING
    instance.submitted_at = datetime.now(UTC)
    attempt = (
        db.scalar(
            select(func.max(ApprovalTask.attempt)).where(
                ApprovalTask.instance_id == instance.id,
                ApprovalTask.stage_id == current_stage.id,
            )
        )
        or 0
    )
    db.add(
        ApprovalTask(
            instance_id=instance.id,
            template_id=instance.template_id,
            stage_id=current_stage.id,
            assigned_approver_role=current_stage.required_approver_role,
            attempt=attempt + 1,
        )
    )
    record_event(
        db,
        action="workflow_instance.resubmitted" if resubmission else "workflow_instance.submitted",
        entity_type="workflow_instance",
        entity_id=instance.id,
        organization_id=instance.organization_id,
        actor_id=actor.id,
        metadata={"stage_position": current_stage.position, "attempt": attempt + 1},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(instance)
    return instance
