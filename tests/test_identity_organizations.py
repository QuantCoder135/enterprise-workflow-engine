"""Authentication and tenant membership tests."""

from conftest import auth, login, register


def test_registration_and_duplicate_email(client):
    user = register(client, "owner@example.com")
    assert user["email"] == "owner@example.com"
    assert "password" not in user and "password_hash" not in user
    duplicate = client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.com", "password": "another-secure-password"},
    )
    assert duplicate.status_code == 409


def test_login_invalid_login_and_profile(client):
    register(client, "member@example.com")
    bad = client.post(
        "/api/v1/auth/login", json={"email": "member@example.com", "password": "incorrect"}
    )
    assert bad.status_code == 401
    token = login(client, "member@example.com")
    profile = client.get("/api/v1/auth/me", headers=auth(token))
    assert profile.status_code == 200
    assert profile.json()["email"] == "member@example.com"
    assert "password_hash" not in profile.json()


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/organizations").status_code == 401


def test_organization_owner_listing_and_member_permissions(client):
    register(client, "owner@example.com")
    owner_token = login(client, "owner@example.com")
    owner_headers = auth(owner_token)
    created = client.post("/api/v1/organizations", json={"name": "North"}, headers=owner_headers)
    assert created.status_code == 201
    org_id = created.json()["id"]
    member_lists = client.get("/api/v1/organizations", headers=owner_headers).json()
    assert [item["id"] for item in member_lists] == [org_id]

    register(client, "member@example.com")
    added = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": "member@example.com", "role": "MEMBER"},
        headers=owner_headers,
    )
    assert added.status_code == 201
    register(client, "outsider@example.com")
    outsider_token = login(client, "outsider@example.com")
    assert client.get("/api/v1/organizations", headers=auth(outsider_token)).json() == []
    denied = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": "outsider@example.com"},
        headers=auth(outsider_token),
    )
    assert denied.status_code == 404


def test_cross_organization_access_denied(client):
    register(client, "one@example.com")
    one = auth(login(client, "one@example.com"))
    organization = client.post(
        "/api/v1/organizations", json={"name": "Private"}, headers=one
    ).json()
    register(client, "two@example.com")
    two = auth(login(client, "two@example.com"))
    response = client.post(
        f"/api/v1/organizations/{organization['id']}/members",
        json={"email": "two@example.com"},
        headers=two,
    )
    assert response.status_code == 404
