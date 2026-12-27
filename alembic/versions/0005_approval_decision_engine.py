"""Add decision metadata and approval attempts."""

import sqlalchemy as sa

from alembic import op

revision = "0005_approval_engine"
down_revision = "0004_workflow_execution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE workflowinstancestatus ADD VALUE IF NOT EXISTS 'CHANGES_REQUESTED'")
    op.drop_constraint("uq_task_instance_stage", "approval_tasks", type_="unique")
    op.add_column(
        "approval_tasks", sa.Column("attempt", sa.Integer(), nullable=False, server_default="1")
    )
    op.add_column("approval_tasks", sa.Column("decided_by", sa.Uuid(), nullable=True))
    op.add_column("approval_tasks", sa.Column("decision_comment", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_approval_tasks_decided_by_users",
        "approval_tasks",
        "users",
        ["decided_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_task_instance_stage_attempt", "approval_tasks", ["instance_id", "stage_id", "attempt"]
    )
    op.alter_column("approval_tasks", "attempt", server_default=None)


def downgrade() -> None:
    op.drop_constraint("uq_task_instance_stage_attempt", "approval_tasks", type_="unique")
    op.drop_constraint("fk_approval_tasks_decided_by_users", "approval_tasks", type_="foreignkey")
    op.drop_column("approval_tasks", "decision_comment")
    op.drop_column("approval_tasks", "decided_by")
    op.drop_column("approval_tasks", "attempt")
    op.create_unique_constraint(
        "uq_task_instance_stage", "approval_tasks", ["instance_id", "stage_id"]
    )
