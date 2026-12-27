"""Workflow template authorization, validation, and lifecycle tests."""

from conftest import auth, login, register


def setup_org(client, email="owner@example.com"):
    register(client, email)
    headers = auth(login(client, email))
    org = client.post("/api/v1/organizations", json={"name": "Org"}, headers=headers).json()
    return headers, org["id"]


def stages(*positions):
    return [
        {"name": f"Stage {pos}", "position": pos, "required_approver_role": "APPROVER"}
        for pos in positions
    ]


def create_payload(org_id, stage_list=None):
    return {
        "organization_id": org_id,
        "name": "Review",
        "stages": stages(1) if stage_list is None else stage_list,
    }


def test_create_multiple_stages_and_order(client):
    headers, org_id = setup_org(client)
    response = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id, stages(2, 1)), headers=headers
    )
    assert response.status_code == 201
    assert [stage["position"] for stage in response.json()["stages"]] == [1, 2]


def test_empty_and_nonsequential_stages_rejected(client):
    headers, org_id = setup_org(client)
    empty = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id, []), headers=headers
    )
    gap = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id, stages(1, 3)), headers=headers
    )
    assert empty.status_code == 422
    assert gap.status_code == 422


def test_invalid_approver_role_rejected(client):
    headers, org_id = setup_org(client)
    bad = [{"name": "A", "position": 1, "required_approver_role": "SUPERUSER"}]
    assert (
        client.post(
            "/api/v1/workflows/templates", json=create_payload(org_id, bad), headers=headers
        ).status_code
        == 422
    )


def test_retrieve_list_and_cross_organization_denied(client):
    owner, org_id = setup_org(client, "a@example.com")
    created = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id), headers=owner
    ).json()
    assert (
        client.get(f"/api/v1/workflows/templates/{created['id']}", headers=owner).status_code == 200
    )
    assert len(client.get("/api/v1/workflows/templates", headers=owner).json()) == 1
    outsider, _ = setup_org(client, "b@example.com")
    assert client.get("/api/v1/workflows/templates", headers=outsider).json() == []
    assert (
        client.get(f"/api/v1/workflows/templates/{created['id']}", headers=outsider).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/workflows/templates/{created['id']}",
            json={"name": "Leaked"},
            headers=outsider,
        ).status_code
        == 404
    )


def test_member_cannot_create_or_modify_template(client):
    owner, org_id = setup_org(client)
    register(client, "ordinary@example.com")
    ordinary = auth(login(client, "ordinary@example.com"))
    client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": "ordinary@example.com", "role": "MEMBER"},
        headers=owner,
    )
    assert (
        client.post(
            "/api/v1/workflows/templates", json=create_payload(org_id), headers=ordinary
        ).status_code
        == 403
    )
    template = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id), headers=owner
    ).json()
    assert (
        client.patch(
            f"/api/v1/workflows/templates/{template['id']}", json={"name": "No"}, headers=ordinary
        ).status_code
        == 403
    )


def test_activation_and_active_immutability(client):
    headers, org_id = setup_org(client)
    template = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id), headers=headers
    ).json()
    active = client.post(f"/api/v1/workflows/templates/{template['id']}/activate", headers=headers)
    assert active.status_code == 200 and active.json()["status"] == "ACTIVE"
    assert (
        client.patch(
            f"/api/v1/workflows/templates/{template['id']}",
            json={"name": "Changed"},
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"/api/v1/workflows/templates/{template['id']}/stages",
            json={"stages": stages(1, 2)},
            headers=headers,
        ).status_code
        == 409
    )


def test_creation_rolls_back_when_stage_insert_fails(client, monkeypatch):
    headers, org_id = setup_org(client)
    from sqlalchemy.orm import Session

    original_commit = Session.commit

    def fail_template_commit(session):
        if any(item.__class__.__name__ == "AuditLog" for item in session.new):
            raise RuntimeError("simulated stage persistence failure")
        return original_commit(session)

    monkeypatch.setattr(Session, "commit", fail_template_commit)
    response = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id), headers=headers
    )
    assert response.status_code == 500
    monkeypatch.setattr(Session, "commit", original_commit)
    assert client.get("/api/v1/workflows/templates", headers=headers).json() == []


def active_template(client, headers, org_id):
    created = client.post(
        "/api/v1/workflows/templates", json=create_payload(org_id), headers=headers
    )
    assert created.status_code == 201
    template = created.json()
    assert (
        client.post(
            f"/api/v1/workflows/templates/{template['id']}/activate", headers=headers
        ).status_code
        == 200
    )
    return template
