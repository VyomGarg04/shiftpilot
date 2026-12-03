from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_register_and_login_outgoing_supervisor(client: TestClient) -> None:
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.outgoing@shiftpilot.io",
            "full_name": "Alex Mercer",
            "password": "StrongPassword123!",
            "role_name": "outgoing_supervisor",
        },
    )
    assert reg_res.status_code == 201
    body = reg_res.json()
    assert body["user"]["email"] == "new.outgoing@shiftpilot.io"
    assert body["user"]["role"]["name"] == "outgoing_supervisor"
    assert body["access_token"]

    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Alex Mercer"


def test_cannot_self_register_as_admin(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@shiftpilot.io",
            "full_name": "Attacker",
            "password": "StrongPassword123!",
            "role_name": "admin",
        },
    )
    assert res.status_code == 403


def test_duplicate_email_registration_rejected(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "outgoing@shiftpilot.io",
            "full_name": "Duplicate",
            "password": "StrongPassword123!",
            "role_name": "outgoing_supervisor",
        },
    )
    assert res.status_code == 409


def test_login_invalid_credentials(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "outgoing@shiftpilot.io", "password": "wrong-password"},
    )
    assert res.status_code == 401


def test_unauthenticated_access_rejected(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401


def test_rbac_user_management_requires_admin(client: TestClient) -> None:
    supervisor_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    forbidden_res = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert forbidden_res.status_code == 403

    admin_token = _login(client, "admin@shiftpilot.io", "AdminPass123!")
    ok_res = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok_res.status_code == 200
    users = ok_res.json()
    assert len(users) >= 3


def test_admin_can_update_user_role_and_deactivate(client: TestClient) -> None:
    admin_token = _login(client, "admin@shiftpilot.io", "AdminPass123!")
    users = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()
    target = next(u for u in users if u["email"] == "incoming@shiftpilot.io")

    role_res = client.patch(
        f"/api/v1/users/{target['id']}/role",
        json={"role_name": "outgoing_supervisor"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert role_res.status_code == 200
    assert role_res.json()["role"]["name"] == "outgoing_supervisor"

    status_res = client.patch(
        f"/api/v1/users/{target['id']}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["is_active"] is False

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "incoming@shiftpilot.io", "password": "Supervisor123!"},
    )
    assert login_res.status_code == 403
