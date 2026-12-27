"""Transactional approval decision services."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.modules.audit.service import record_event
from app.modules.memberships.models import Membership
from app.modules.users.models import User
from app.modules.workflows.models import (
    ApprovalTask,
    ApprovalTaskStatus,
    WorkflowInstance,
    WorkflowInstanceStatus,
    WorkflowStage,
)


class TaskNotFound(Exception):
    pass


class TaskForbidden(Exception):
    pass


class TaskConflict(Exception):
    pass


def _locked_task(db: Session, actor: User, task_id: uuid.UUID):
    row = db.execute(
        select(ApprovalTask, WorkflowInstance, WorkflowStage, Membership)
        .join(WorkflowInstance, WorkflowInstance.id == ApprovalTask.instance_id)
        .join(WorkflowStage, WorkflowStage.id == ApprovalTask.stage_id)
        .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
        .where(ApprovalTask.id == task_id, Membership.user_id == actor.id)
        .with_for_update()
    ).first()
    if row is None:
        raise TaskNotFound
    task, instance, stage, membership = row
    if (
        stage.template_id != instance.template_id
        or task.template_id != instance.template_id
        or instance.current_stage_position != stage.position
    ):
        raise TaskConflict
    if membership.role != task.assigned_approver_role:
        raise TaskForbidden
    if instance.created_by == actor.id:
        raise TaskForbidden
    if (
        task.status != ApprovalTaskStatus.PENDING
        or instance.status != WorkflowInstanceStatus.PENDING
    ):
        raise TaskConflict
    return task, instance, stage


def list_visible_tasks(db: Session, actor: User) -> list[ApprovalTask]:
    return list(
        db.scalars(
            select(ApprovalTask)
            .join(WorkflowInstance, WorkflowInstance.id == ApprovalTask.instance_id)
            .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
            .where(Membership.user_id == actor.id)
            .options(selectinload(ApprovalTask.instance))
            .order_by(ApprovalTask.created_at.desc())
        )
        .unique()
        .all()
    )


def get_visible_task(db: Session, actor: User, task_id: uuid.UUID) -> ApprovalTask:
    task = (
        db.scalars(
            select(ApprovalTask)
            .join(WorkflowInstance, WorkflowInstance.id == ApprovalTask.instance_id)
            .join(Membership, Membership.organization_id == WorkflowInstance.organization_id)
            .where(ApprovalTask.id == task_id, Membership.user_id == actor.id)
            .options(selectinload(ApprovalTask.instance))
        )
        .unique()
        .first()
    )
    if task is None:
        raise TaskNotFound
    return task


def _record_decision(
    db: Session, actor: User, task_id: uuid.UUID, status: ApprovalTaskStatus, comment: str | None
) -> tuple[ApprovalTask, WorkflowInstance, WorkflowStage]:
    task, instance, stage = _locked_task(db, actor, task_id)
    # Conditional update is a second guard for backends without effective row locks.
    result = db.execute(
        update(ApprovalTask)
        .where(ApprovalTask.id == task_id, ApprovalTask.status == ApprovalTaskStatus.PENDING)
        .values(
            status=status,
            completed_at=datetime.now(UTC),
            decided_by=actor.id,
            decision_comment=comment,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise TaskConflict
    return task, instance, stage


def approve_task(
    db: Session, actor: User, task_id: uuid.UUID, comment: str | None
) -> WorkflowInstance:
    task, instance, stage = _record_decision(
        db, actor, task_id, ApprovalTaskStatus.APPROVED, comment
    )
    next_stage = db.scalar(
        select(WorkflowStage)
        .where(
            WorkflowStage.template_id == instance.template_id,
            WorkflowStage.position > stage.position,
        )
        .order_by(WorkflowStage.position)
        .limit(1)
        .with_for_update()
    )
    if next_stage is None:
        instance.status = WorkflowInstanceStatus.APPROVED
        record_event(
            db,
            action="workflow_instance.completed",
            entity_type="workflow_instance",
            entity_id=instance.id,
            organization_id=instance.organization_id,
            actor_id=actor.id,
        )
    else:
        instance.current_stage_position = next_stage.position
        db.add(
            ApprovalTask(
                instance_id=instance.id,
                template_id=instance.template_id,
                stage_id=next_stage.id,
                assigned_approver_role=next_stage.required_approver_role,
                attempt=1,
            )
        )
    record_event(
        db,
        action="approval.approved",
        entity_type="approval_task",
        entity_id=task.id,
        organization_id=instance.organization_id,
        actor_id=actor.id,
        metadata={"stage_position": stage.position, "attempt": task.attempt},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(instance)
    return instance


def reject_task(db: Session, actor: User, task_id: uuid.UUID, reason: str) -> WorkflowInstance:
    _task, instance, _stage = _record_decision(
        db, actor, task_id, ApprovalTaskStatus.REJECTED, reason
    )
    instance.status = WorkflowInstanceStatus.REJECTED
    record_event(
        db,
        action="approval.rejected",
        entity_type="approval_task",
        entity_id=_task.id,
        organization_id=instance.organization_id,
        actor_id=actor.id,
        metadata={"stage_position": _stage.position},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(instance)
    return instance


def request_changes(db: Session, actor: User, task_id: uuid.UUID, reason: str) -> WorkflowInstance:
    _task, instance, _stage = _record_decision(
        db, actor, task_id, ApprovalTaskStatus.CHANGES_REQUESTED, reason
    )
    instance.status = WorkflowInstanceStatus.CHANGES_REQUESTED
    record_event(
        db,
        action="approval.changes_requested",
        entity_type="approval_task",
        entity_id=_task.id,
        organization_id=instance.organization_id,
        actor_id=actor.id,
        metadata={"stage_position": _stage.position},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(instance)
    return instance
