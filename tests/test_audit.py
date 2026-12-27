"""Audit event persistence, filtering, and tenant access tests."""

from conftest import auth, login, register


def test_audit_events_are_written_and_secrets_excluded(client):
    register(client, "audit-owner@example.com")
    headers = auth(login(client, "audit-owner@example.com"))
    org = client.post("/api/v1/organizations", json={"name": "Audited"}, headers=headers).json()
    created = client.post(
        "/api/v1/workflows/templates",
        json={
            "organization_id": org["id"],
            "name": "Review",
            "stages": [{"name": "Approve", "position": 1, "required_approver_role": "APPROVER"}],
        },
        headers=headers,
    )
    assert created.status_code == 201
    logs = client.get("/api/v1/audit-logs", headers=headers).json()
    actions = {row["action"] for row in logs}
    assert {"organization.created", "workflow_template.created"} <= actions
    assert all(
        "password" not in str(row).lower() and "token" not in str(row).lower() for row in logs
    )
    filtered = client.get(
        "/api/v1/audit-logs",
        params={"organization_id": org["id"], "action": "workflow_template.created"},
        headers=headers,
    )
    assert filtered.status_code == 200 and len(filtered.json()) == 1
    audit_id = filtered.json()[0]["id"]
    assert client.get(f"/api/v1/audit-logs/{audit_id}", headers=headers).status_code == 200


def test_audit_logs_are_tenant_scoped(client):
    register(client, "audit-a@example.com")
    owner = auth(login(client, "audit-a@example.com"))
    client.post("/api/v1/organizations", json={"name": "A"}, headers=owner)
    target = client.get("/api/v1/audit-logs", headers=owner).json()[0]["id"]
    register(client, "audit-b@example.com")
    outsider = auth(login(client, "audit-b@example.com"))
    assert client.get("/api/v1/audit-logs", headers=outsider).json() == []
    assert client.get(f"/api/v1/audit-logs/{target}", headers=outsider).status_code == 404
    assert (
        client.get(
            "/api/v1/audit-logs",
            params={"organization_id": "00000000-0000-0000-0000-000000000001"},
            headers=outsider,
        ).json()
        == []
    )
