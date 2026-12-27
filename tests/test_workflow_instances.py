"""Workflow execution tests using the isolated SQLite test database."""

from conftest import auth, login, register
from sqlalchemy.orm import Session


def setup_active_template(client, email="requester@example.com"):
    register(client, email)
    headers = auth(login(client, email))
    organization = client.post(
        "/api/v1/organizations", json={"name": "Execution Org"}, headers=headers
    ).json()
    template = client.post(
        "/api/v1/workflows/templates",
        json={
            "organization_id": organization["id"],
            "name": "Purchase",
            "stages": [
                {"name": "Manager", "position": 1, "required_approver_role": "MANAGER"},
                {"name": "Owner", "position": 2, "required_approver_role": "OWNER"},
            ],
        },
        headers=headers,
    ).json()
    client.post(f"/api/v1/workflows/templates/{template['id']}/activate", headers=headers)
    return headers, organization["id"], template


def create_instance(client, headers, org_id, template_id):
    return client.post(
        "/api/v1/workflows/instances",
        json={
            "organization_id": org_id,
            "template_id": template_id,
            "title": "Laptop purchase",
            "description": "For engineering",
            "request_data": {"amount": 1250, "currency": "USD"},
        },
        headers=headers,
    )


def test_draft_create_list_retrieve_and_edit(client):
    headers, org_id, template = setup_active_template(client)
    created = create_instance(client, headers, org_id, template["id"])
    assert created.status_code == 201 and created.json()["status"] == "DRAFT"
    instance_id = created.json()["id"]
    assert len(client.get("/api/v1/workflows/instances", headers=headers).json()) == 1
    assert (
        client.get(f"/api/v1/workflows/instances/{instance_id}", headers=headers).status_code == 200
    )
    updated = client.patch(
        f"/api/v1/workflows/instances/{instance_id}",
        json={"title": "Updated", "request_data": {"amount": 999}},
        headers=headers,
    )
    assert updated.status_code == 200 and updated.json()["title"] == "Updated"


def test_inactive_foreign_template_and_cross_tenant_denied(client):
    owner, org_id, template = setup_active_template(client, "one@example.com")
    inactive = client.post(
        "/api/v1/workflows/templates",
        json={
            "organization_id": org_id,
            "name": "Draft",
            "stages": [{"name": "A", "position": 1, "required_approver_role": "APPROVER"}],
        },
        headers=owner,
    ).json()
    assert create_instance(client, owner, org_id, inactive["id"]).status_code == 404
    register(client, "two@example.com")
    outsider = auth(login(client, "two@example.com"))
    assert create_instance(client, outsider, org_id, template["id"]).status_code == 404
    own, own_org, own_template = (
        setup_active_template(client, "two@example.com") if False else (None, None, None)
    )
    # Cross-tenant IDs do not reveal an instance created by the first organization.
    created = create_instance(client, owner, org_id, template["id"]).json()
    assert (
        client.get(f"/api/v1/workflows/instances/{created['id']}", headers=outsider).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/workflows/instances/{created['id']}", json={"title": "x"}, headers=outsider
        ).status_code
        == 404
    )


def test_submit_creates_one_task_for_first_stage_and_blocks_edits(client):
    headers, org_id, template = setup_active_template(client)
    created = create_instance(client, headers, org_id, template["id"]).json()
    submitted = client.post(f"/api/v1/workflows/instances/{created['id']}/submit", headers=headers)
    assert submitted.status_code == 200
    data = submitted.json()
    assert data["status"] == "PENDING"
    assert data["current_stage_position"] == 1
    assert len(data["tasks"]) == 1
    assert data["tasks"][0]["stage_id"] == template["stages"][0]["id"]
    assert data["tasks"][0]["assigned_approver_role"] == "MANAGER"
    assert (
        client.post(
            f"/api/v1/workflows/instances/{created['id']}/submit", headers=headers
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/workflows/instances/{created['id']}", json={"title": "late"}, headers=headers
        ).status_code
        == 409
    )


def test_non_creator_member_cannot_edit_or_submit(client):
    owner, org_id, template = setup_active_template(client)
    register(client, "member@example.com")
    member = auth(login(client, "member@example.com"))
    client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": "member@example.com", "role": "MEMBER"},
        headers=owner,
    )
    instance = create_instance(client, owner, org_id, template["id"]).json()
    assert (
        client.patch(
            f"/api/v1/workflows/instances/{instance['id']}", json={"title": "no"}, headers=member
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workflows/instances/{instance['id']}/submit", headers=member
        ).status_code
        == 403
    )


def test_submit_rolls_back_instance_and_task_on_commit_failure(client, monkeypatch):
    headers, org_id, template = setup_active_template(client)
    instance = create_instance(client, headers, org_id, template["id"]).json()
    original_commit = Session.commit

    def fail_task_commit(session):
        if any(item.__class__.__name__ == "ApprovalTask" for item in session.new):
            raise RuntimeError("simulated task persistence failure")
        return original_commit(session)

    monkeypatch.setattr(Session, "commit", fail_task_commit)
    response = client.post(f"/api/v1/workflows/instances/{instance['id']}/submit", headers=headers)
    assert response.status_code == 500
    monkeypatch.setattr(Session, "commit", original_commit)
    current = client.get(f"/api/v1/workflows/instances/{instance['id']}", headers=headers).json()
    assert current["status"] == "DRAFT" and current["tasks"] == []
