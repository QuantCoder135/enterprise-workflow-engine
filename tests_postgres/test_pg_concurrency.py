"""Real PostgreSQL locking and integrity tests; never targets the development DB."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.memberships.models import Membership, OrganizationRole
from app.modules.organizations.models import Organization
from app.modules.users.models import User
from app.modules.workflows.approval_service import (
    TaskConflict,
    TaskForbidden,
    TaskNotFound,
    approve_task,
    get_visible_task,
    reject_task,
)
from app.modules.workflows.execution_service import (
    InstanceConflict,
    InstanceNotFound,
    get_instance,
    submit_instance,
)
from app.modules.workflows.models import (
    ApprovalTask,
    ApprovalTaskStatus,
    TemplateStatus,
    WorkflowInstance,
    WorkflowInstanceStatus,
    WorkflowStage,
    WorkflowTemplate,
)
from app.modules.workflows.service import TemplateNotFound

settings = get_settings()


@pytest.fixture(scope="session", autouse=True)
def require_dedicated_postgres_database():
    if not settings.database_name.endswith("_test"):
        pytest.fail("PostgreSQL tests require DATABASE_NAME ending in _test")
    if os.getenv("EWE_RUN_POSTGRES_TESTS") != "1":
        pytest.fail("Set EWE_RUN_POSTGRES_TESTS=1 to opt into PostgreSQL tests")


@pytest.fixture
def scenario():
    """Create an isolated tenant and workflow in the dedicated test database."""
    suffix = uuid.uuid4().hex
    with SessionLocal() as db:
        requester = User(email=f"requester-{suffix}@example.com", password_hash="test-hash")
        approver = User(email=f"approver-{suffix}@example.com", password_hash="test-hash")
        outsider = User(email=f"outsider-{suffix}@example.com", password_hash="test-hash")
        organization = Organization(name=f"PG integration {suffix}")
        db.add_all([requester, approver, outsider, organization])
        db.flush()
        db.add_all(
            [
                Membership(
                    organization_id=organization.id,
                    user_id=requester.id,
                    role=OrganizationRole.OWNER,
                ),
                Membership(
                    organization_id=organization.id,
                    user_id=approver.id,
                    role=OrganizationRole.APPROVER,
                ),
            ]
        )
        template = WorkflowTemplate(
            organization_id=organization.id,
            name="PG template",
            status=TemplateStatus.ACTIVE,
            created_by=requester.id,
        )
        db.add(template)
        db.flush()
        stage1 = WorkflowStage(
            template_id=template.id,
            name="First",
            position=1,
            required_approver_role=OrganizationRole.APPROVER,
        )
        stage2 = WorkflowStage(
            template_id=template.id,
            name="Second",
            position=2,
            required_approver_role=OrganizationRole.APPROVER,
        )
        db.add_all([stage1, stage2])
        db.flush()
        instance = WorkflowInstance(
            organization_id=organization.id,
            template_id=template.id,
            created_by=requester.id,
            title="Concurrent request",
            request_data={},
            status=WorkflowInstanceStatus.DRAFT,
        )
        db.add(instance)
        db.commit()
        data = (
            requester.id,
            approver.id,
            outsider.id,
            organization.id,
            template.id,
            stage1.id,
            stage2.id,
            instance.id,
        )
    yield data
    # Isolated test-database cleanup only. Audit rows retain historical null references.
    requester_id, approver_id, outsider_id, org_id, _template_id, _s1, _s2, instance_id = data
    with SessionLocal() as db:
        db.execute(delete(ApprovalTask).where(ApprovalTask.instance_id == instance_id))
        db.execute(delete(WorkflowInstance).where(WorkflowInstance.id == instance_id))
        db.execute(delete(WorkflowTemplate).where(WorkflowTemplate.id == _template_id))
        db.execute(delete(Membership).where(Membership.organization_id == org_id))
        db.execute(delete(Organization).where(Organization.id == org_id))
        db.execute(delete(User).where(User.id.in_([requester_id, approver_id, outsider_id])))
        db.commit()


def _submit(instance_id, requester_id, barrier):
    barrier.wait()
    with SessionLocal() as db:
        actor = db.get(User, requester_id)
        try:
            submit_instance(db, actor, instance_id)
            return "ok"
        except InstanceConflict:
            db.rollback()
            return "conflict"


def _approve(task_id, approver_id, barrier, reject=False):
    barrier.wait()
    with SessionLocal() as db:
        actor = db.get(User, approver_id)
        try:
            if reject:
                reject_task(db, actor, task_id, "Concurrent terminal rejection reason")
            else:
                approve_task(db, actor, task_id, "Concurrent approval")
            return "ok"
        except (TaskConflict, TaskForbidden):
            db.rollback()
            return "conflict"


def test_duplicate_submission_creates_one_initial_task(scenario):
    requester_id, _approver, _outsider, _org, _template, stage1, _stage2, instance_id = scenario
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _submit(instance_id, requester_id, barrier), range(2)))
    assert sorted(results) == ["conflict", "ok"]
    with SessionLocal() as db:
        tasks = db.scalars(
            select(ApprovalTask).where(
                ApprovalTask.instance_id == instance_id, ApprovalTask.stage_id == stage1
            )
        ).all()
        assert len(tasks) == 1
        assert tasks[0].status == ApprovalTaskStatus.PENDING
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.entity_id == instance_id,
                    AuditLog.action == "workflow_instance.submitted",
                )
            )
            == 1
        )


def test_simultaneous_approvals_create_one_decision_audit_and_next_task(scenario):
    requester_id, approver_id, _outsider, org_id, template_id, stage1, stage2, instance_id = (
        scenario
    )
    with SessionLocal() as db:
        submit_instance(db, db.get(User, requester_id), instance_id)
        task = db.scalar(select(ApprovalTask).where(ApprovalTask.instance_id == instance_id))
        task_id = task.id
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _approve(task_id, approver_id, barrier), range(2)))
    assert sorted(results) == ["conflict", "ok"]
    with SessionLocal() as db:
        tasks = db.scalars(
            select(ApprovalTask).where(ApprovalTask.instance_id == instance_id)
        ).all()
        assert (
            sum(
                task.stage_id == stage1 and task.status == ApprovalTaskStatus.APPROVED
                for task in tasks
            )
            == 1
        )
        assert (
            sum(
                task.stage_id == stage2 and task.status == ApprovalTaskStatus.PENDING
                for task in tasks
            )
            == 1
        )
        audit_count = db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.organization_id == org_id,
                AuditLog.action == "approval.approved",
                AuditLog.entity_id == task_id,
            )
        )
        assert audit_count == 1


def test_simultaneous_approve_and_reject_has_one_winner(scenario):
    requester_id, approver_id, _outsider, _org, _template, _s1, _s2, instance_id = scenario
    with SessionLocal() as db:
        submit_instance(db, db.get(User, requester_id), instance_id)
        task_id = db.scalar(select(ApprovalTask.id).where(ApprovalTask.instance_id == instance_id))
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(_approve, task_id, approver_id, barrier, False),
            pool.submit(_approve, task_id, approver_id, barrier, True),
        ]
        results = [future.result() for future in futures]
    assert sorted(results) == ["conflict", "ok"]
    with SessionLocal() as db:
        task = db.get(ApprovalTask, task_id)
        assert task.status in (ApprovalTaskStatus.APPROVED, ApprovalTaskStatus.REJECTED)
        assert task.decided_by == approver_id and task.completed_at is not None
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.entity_id == task_id,
                    AuditLog.action.in_(["approval.approved", "approval.rejected"]),
                )
            )
            == 1
        )


def test_rollback_keeps_task_instance_and_audit_unchanged(scenario, monkeypatch):
    requester_id, approver_id, _outsider, org_id, _template, _s1, _s2, instance_id = scenario
    with SessionLocal() as db:
        submit_instance(db, db.get(User, requester_id), instance_id)
        task_id = db.scalar(select(ApprovalTask.id).where(ApprovalTask.instance_id == instance_id))
    original_commit = Session.commit

    def fail_commit(session):
        if any(obj.__class__ is AuditLog for obj in session.new):
            raise RuntimeError("injected failure")
        return original_commit(session)

    monkeypatch.setattr(Session, "commit", fail_commit)
    with SessionLocal() as db:
        with pytest.raises(RuntimeError):
            approve_task(db, db.get(User, approver_id), task_id, "Must roll back")
        db.rollback()
    monkeypatch.setattr(Session, "commit", original_commit)
    with SessionLocal() as db:
        task = db.get(ApprovalTask, task_id)
        instance = db.get(WorkflowInstance, instance_id)
        assert task.status == ApprovalTaskStatus.PENDING and task.decided_by is None
        assert instance.status == WorkflowInstanceStatus.PENDING
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.organization_id == org_id,
                    AuditLog.action == "approval.approved",
                    AuditLog.entity_id == task_id,
                )
            )
            == 0
        )


def test_foreign_keys_and_unique_task_attempt_integrity(scenario):
    requester_id, _approver, _outsider, org_id, template_id, stage1, _s2, instance_id = scenario
    with SessionLocal() as db:
        foreign_org = Organization(name="Foreign relation test")
        db.add(foreign_org)
        db.flush()
        db.add(
            WorkflowInstance(
                organization_id=foreign_org.id,
                template_id=template_id,
                created_by=requester_id,
                title="Invalid tenant/template pair",
                request_data={},
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        submit_instance(db, db.get(User, requester_id), instance_id)
        task_id = db.scalar(select(ApprovalTask.id).where(ApprovalTask.instance_id == instance_id))
        task = db.get(ApprovalTask, task_id)
        duplicate = ApprovalTask(
            instance_id=instance_id,
            template_id=template_id,
            stage_id=stage1,
            assigned_approver_role=task.assigned_approver_role,
            attempt=task.attempt,
        )
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_postgres_tenant_isolation_for_templates_instances_tasks_and_audit(scenario):
    from app.modules.audit.service import get_audit_log, record_event
    from app.modules.workflows.service import get_template

    requester_id, approver_id, outsider_id, org_id, template_id, _s1, _s2, instance_id = scenario
    with SessionLocal() as db:
        requester = db.get(User, requester_id)
        approver = db.get(User, approver_id)
        outsider = db.get(User, outsider_id)
        with pytest.raises(TemplateNotFound):
            get_template(db, outsider, template_id)
        with pytest.raises(InstanceNotFound):
            get_instance(db, outsider, instance_id)
        record = record_event(
            db,
            action="pg.test",
            entity_type="workflow_instance",
            entity_id=instance_id,
            organization_id=org_id,
            actor_id=requester_id,
        )
        db.commit()
        audit_id = record.id
        assert get_audit_log(db, requester, audit_id) is not None
        assert get_audit_log(db, outsider, audit_id) is None
        submit_instance(db, requester, instance_id)
        task_id = db.scalar(select(ApprovalTask.id).where(ApprovalTask.instance_id == instance_id))
        with pytest.raises(TaskNotFound):
            get_visible_task(db, outsider, task_id)
        assert get_visible_task(db, approver, task_id).id == task_id
