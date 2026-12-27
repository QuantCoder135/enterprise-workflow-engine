"""Approval decisions, revision lifecycle, and tenant authorization tests."""

from conftest import auth, login, register


def workflow(client, stages=2):
    register(client, "requester@example.com")
    requester = auth(login(client, "requester@example.com"))
    org = client.post(
        "/api/v1/organizations", json={"name": "Approval Org"}, headers=requester
    ).json()
    template = client.post(
        "/api/v1/workflows/templates",
        json={
            "organization_id": org["id"],
            "name": "Approval",
            "stages": [
                {"name": f"Stage {n}", "position": n, "required_approver_role": "APPROVER"}
                for n in range(1, stages + 1)
            ],
        },
        headers=requester,
    ).json()
    client.post(f"/api/v1/workflows/templates/{template['id']}/activate", headers=requester)
    register(client, "approver@example.com")
    approver = auth(login(client, "approver@example.com"))
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "approver@example.com", "role": "APPROVER"},
        headers=requester,
    )
    instance = client.post(
        "/api/v1/workflows/instances",
        json={
            "organization_id": org["id"],
            "template_id": template["id"],
            "title": "Request",
            "request_data": {},
        },
        headers=requester,
    ).json()
    client.post(f"/api/v1/workflows/instances/{instance['id']}/submit", headers=requester)
    task = client.get("/api/v1/approvals/tasks", headers=approver).json()[0]
    return requester, approver, org["id"], template, instance["id"], task["id"]


def test_approval_authorization_self_approval_and_cross_org(client):
    requester, approver, _org, _template, _instance, task_id = workflow(client)
    self_task = client.get("/api/v1/approvals/tasks", headers=requester).json()[0]
    assert (
        client.post(
            f"/api/v1/approvals/tasks/{self_task['id']}/approve", json={}, headers=requester
        ).status_code
        == 403
    )
    register(client, "outsider@example.com")
    outsider = auth(login(client, "outsider@example.com"))
    assert client.get(f"/api/v1/approvals/tasks/{task_id}", headers=outsider).status_code == 404
    assert (
        client.post(
            f"/api/v1/approvals/tasks/{task_id}/approve", json={}, headers=outsider
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/approvals/tasks/{task_id}", headers=approver).status_code == 200


def test_approve_advances_and_final_stage_completes(client):
    _requester, approver, _org, _template, instance_id, task_id = workflow(client, stages=2)
    first = client.post(
        f"/api/v1/approvals/tasks/{task_id}/approve",
        json={"comment": "Looks good"},
        headers=approver,
    )
    assert first.status_code == 200 and first.json()["status"] == "PENDING"
    current = client.get(f"/api/v1/workflows/instances/{instance_id}", headers=approver).json()
    assert current["current_stage_position"] == 2
    assert len(current["tasks"]) == 2
    second_id = next(task["id"] for task in current["tasks"] if task["status"] == "PENDING")
    final = client.post(f"/api/v1/approvals/tasks/{second_id}/approve", json={}, headers=approver)
    assert final.status_code == 200 and final.json()["status"] == "APPROVED"


def test_reject_requires_reason_and_is_terminal(client):
    _requester, approver, _org, _template, instance_id, task_id = workflow(client)
    assert (
        client.post(
            f"/api/v1/approvals/tasks/{task_id}/reject", json={"comment": "no"}, headers=approver
        ).status_code
        == 422
    )
    rejected = client.post(
        f"/api/v1/approvals/tasks/{task_id}/reject",
        json={"comment": "Insufficient supporting documents"},
        headers=approver,
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "REJECTED"
    assert (
        client.post(
            f"/api/v1/approvals/tasks/{task_id}/approve", json={}, headers=approver
        ).status_code
        == 409
    )
    assert (
        client.get(f"/api/v1/workflows/instances/{instance_id}", headers=approver).json()["tasks"][
            0
        ]["status"]
        == "REJECTED"
    )


def test_request_changes_revision_and_resubmission_preserve_history(client):
    requester, approver, _org, _template, instance_id, task_id = workflow(client)
    changed = client.post(
        f"/api/v1/approvals/tasks/{task_id}/request-changes",
        json={"comment": "Please attach a detailed cost breakdown"},
        headers=approver,
    )
    assert changed.status_code == 200 and changed.json()["status"] == "CHANGES_REQUESTED"
    assert (
        client.patch(
            f"/api/v1/workflows/instances/{instance_id}",
            json={"title": "Revised"},
            headers=approver,
        ).status_code
        == 403
    )
    revised = client.patch(
        f"/api/v1/workflows/instances/{instance_id}", json={"title": "Revised"}, headers=requester
    )
    assert revised.status_code == 200
    submitted = client.post(f"/api/v1/workflows/instances/{instance_id}/submit", headers=requester)
    assert submitted.status_code == 200
    tasks = submitted.json()["tasks"]
    assert len(tasks) == 2
    assert tasks[0]["status"] == "CHANGES_REQUESTED" and tasks[0]["attempt"] == 1
    assert tasks[1]["status"] == "PENDING" and tasks[1]["attempt"] == 2
    assert (
        client.post(
            f"/api/v1/approvals/tasks/{task_id}/approve", json={}, headers=approver
        ).status_code
        == 409
    )


def test_duplicate_decisions_only_one_wins(client):
    _requester, approver, _org, _template, _instance, task_id = workflow(client)
    first = client.post(f"/api/v1/approvals/tasks/{task_id}/approve", json={}, headers=approver)
    second = client.post(
        f"/api/v1/approvals/tasks/{task_id}/reject",
        json={"comment": "This cannot be approved"},
        headers=approver,
    )
    assert first.status_code == 200
    assert second.status_code == 409
