"""Approval task listing and decision routes."""

import uuid

from fastapi import APIRouter, HTTPException

from app.modules.auth.dependencies import CurrentUser, DbSession
from app.modules.workflows.approval_service import (
    TaskConflict,
    TaskForbidden,
    TaskNotFound,
    approve_task,
    get_visible_task,
    list_visible_tasks,
    reject_task,
    request_changes,
)
from app.modules.workflows.execution_schemas import (
    DecisionRequest,
    ExplanationRequest,
    TaskDetail,
    TaskRead,
)

router = APIRouter(prefix="/approvals/tasks", tags=["approvals"])


def task_error(exc: Exception) -> HTTPException:
    if isinstance(exc, TaskNotFound):
        return HTTPException(status_code=404, detail="Approval task not found")
    if isinstance(exc, TaskForbidden):
        return HTTPException(status_code=403, detail="Not authorised for this approval stage")
    return HTTPException(status_code=409, detail="Approval task is no longer actionable")


@router.get("", response_model=list[TaskRead])
def listing(user: CurrentUser, db: DbSession):
    return list_visible_tasks(db, user)


@router.get("/{task_id}", response_model=TaskDetail)
def retrieve(task_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        task = get_visible_task(db, user, task_id)
        return {
            "id": task.id,
            "instance_id": task.instance_id,
            "stage_id": task.stage_id,
            "assigned_approver_role": task.assigned_approver_role,
            "status": task.status,
            "created_at": task.created_at,
            "completed_at": task.completed_at,
            "decided_by": task.decided_by,
            "decision_comment": task.decision_comment,
            "attempt": task.attempt,
            "request_title": task.instance.title,
            "request_description": task.instance.description,
            "request_data": task.instance.request_data,
        }
    except TaskNotFound as exc:
        raise task_error(exc) from None


@router.post("/{task_id}/approve")
def approve(task_id: uuid.UUID, payload: DecisionRequest, user: CurrentUser, db: DbSession):
    try:
        instance = approve_task(db, user, task_id, payload.comment)
        return {"instance_id": instance.id, "status": instance.status}
    except (TaskNotFound, TaskForbidden, TaskConflict) as exc:
        raise task_error(exc) from None


@router.post("/{task_id}/reject")
def reject(task_id: uuid.UUID, payload: ExplanationRequest, user: CurrentUser, db: DbSession):
    try:
        instance = reject_task(db, user, task_id, payload.comment)
        return {"instance_id": instance.id, "status": instance.status}
    except (TaskNotFound, TaskForbidden, TaskConflict) as exc:
        raise task_error(exc) from None


@router.post("/{task_id}/request-changes")
def change_request(
    task_id: uuid.UUID, payload: ExplanationRequest, user: CurrentUser, db: DbSession
):
    try:
        instance = request_changes(db, user, task_id, payload.comment)
        return {"instance_id": instance.id, "status": instance.status}
    except (TaskNotFound, TaskForbidden, TaskConflict) as exc:
        raise task_error(exc) from None
