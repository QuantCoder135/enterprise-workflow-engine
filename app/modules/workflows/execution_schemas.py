"""Workflow execution request and response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.memberships.models import OrganizationRole
from app.modules.workflows.models import ApprovalTaskStatus, WorkflowInstanceStatus


class InstanceCreate(BaseModel):
    organization_id: uuid.UUID
    template_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    request_data: dict[str, Any] = Field(default_factory=dict)


class InstanceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    request_data: dict[str, Any] = Field(default_factory=dict)


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instance_id: uuid.UUID
    stage_id: uuid.UUID
    assigned_approver_role: OrganizationRole
    status: ApprovalTaskStatus
    created_at: datetime
    completed_at: datetime | None
    decided_by: uuid.UUID | None
    decision_comment: str | None
    attempt: int


class TaskDetail(TaskRead):
    instance_id: uuid.UUID
    request_title: str
    request_description: str | None
    request_data: dict[str, Any]


class DecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=5000)


class ExplanationRequest(BaseModel):
    comment: str = Field(min_length=10, max_length=5000)

    @field_validator("comment")
    @classmethod
    def meaningful_comment(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("A meaningful explanation of at least 10 characters is required")
        return value


class InstanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    template_id: uuid.UUID
    created_by: uuid.UUID
    title: str
    description: str | None
    request_data: dict[str, Any]
    status: WorkflowInstanceStatus
    current_stage_position: int | None
    created_at: datetime
    submitted_at: datetime | None
    updated_at: datetime
    tasks: list[TaskRead]
