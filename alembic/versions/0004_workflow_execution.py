"""Add workflow instances and approval tasks."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_workflow_execution"
down_revision = "0003_workflow_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_template_id_org", "workflow_templates", ["id", "organization_id"]
    )
    op.create_unique_constraint("uq_stage_id_template", "workflow_stages", ["id", "template_id"])
    op.create_table(
        "workflow_instances",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("request_data", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "PENDING",
                "APPROVED",
                "REJECTED",
                "CANCELLED",
                name="workflowinstancestatus",
            ),
            nullable=False,
        ),
        sa.Column("current_stage_position", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["template_id", "organization_id"],
            ["workflow_templates.id", "workflow_templates.organization_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "template_id", name="uq_instance_id_template"),
    )
    op.create_index(
        "ix_workflow_instances_organization_id", "workflow_instances", ["organization_id"]
    )
    op.create_index("ix_workflow_instances_template_id", "workflow_instances", ["template_id"])
    op.create_index("ix_workflow_instances_created_by", "workflow_instances", ["created_by"])
    op.create_table(
        "approval_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("instance_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("stage_id", sa.Uuid(), nullable=False),
        sa.Column(
            "assigned_approver_role",
            postgresql.ENUM(name="organizationrole", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "APPROVED",
                "REJECTED",
                "CHANGES_REQUESTED",
                "CANCELLED",
                name="approvaltaskstatus",
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["instance_id", "template_id"],
            ["workflow_instances.id", "workflow_instances.template_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["stage_id", "template_id"],
            ["workflow_stages.id", "workflow_stages.template_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("instance_id", "stage_id", name="uq_task_instance_stage"),
    )
    op.create_index("ix_approval_tasks_instance_id", "approval_tasks", ["instance_id"])
    op.create_index("ix_approval_tasks_stage_id", "approval_tasks", ["stage_id"])


def downgrade() -> None:
    op.drop_index("ix_approval_tasks_stage_id", table_name="approval_tasks")
    op.drop_index("ix_approval_tasks_instance_id", table_name="approval_tasks")
    op.drop_table("approval_tasks")
    op.drop_index("ix_workflow_instances_created_by", table_name="workflow_instances")
    op.drop_index("ix_workflow_instances_template_id", table_name="workflow_instances")
    op.drop_index("ix_workflow_instances_organization_id", table_name="workflow_instances")
    op.drop_table("workflow_instances")
    op.drop_constraint("uq_stage_id_template", "workflow_stages", type_="unique")
    op.drop_constraint("uq_template_id_org", "workflow_templates", type_="unique")
