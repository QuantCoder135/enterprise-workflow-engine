"""Workflow template API schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.memberships.models import OrganizationRole
from app.modules.workflows.models import TemplateStatus


class StageInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    position: int = Field(ge=1)
    required_approver_role: OrganizationRole


class TemplateCreate(BaseModel):
    organization_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    stages: list[StageInput] = Field(min_length=1)


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None


class StagesReplace(BaseModel):
    stages: list[StageInput] = Field(min_length=1)


class StageRead(StageInput):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


class TemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None
    status: TemplateStatus
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    stages: list[StageRead]
