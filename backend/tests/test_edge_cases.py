from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_empty_and_oversized_file_uploads_rejected(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)

    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {token}"}).json()
    h = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"]},
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    empty_res = client.post(
        f"/api/v1/handovers/{h['id']}/uploads",
        data={"file_type": "csv"},
        files={"file": ("empty.csv", b"", "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert empty_res.status_code == 400

    oversized = b"a" * (1024 * 1024 + 10)
    big_res = client.post(
        f"/api/v1/handovers/{h['id']}/uploads",
        data={"file_type": "csv"},
        files={"file": ("big.csv", oversized, "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert big_res.status_code == 413


def test_submitted_handover_locks_edits_and_resubmission(client: TestClient) -> None:
    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {token}"}).json()
    h = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"]},
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    issue = client.post(
        f"/api/v1/handovers/{h['id']}/issues",
        json={
            "title": "Minor belt wear",
            "description": "Belt wear on CONV-03.",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    sub1 = client.post(
        f"/api/v1/handovers/{h['id']}/submit",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert sub1.status_code == 200

    # Re-submitting returns 409
    sub2 = client.post(
        f"/api/v1/handovers/{h['id']}/submit",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert sub2.status_code == 409

    # Adding notes or editing issues after submission returns 409
    note_after = client.post(
        f"/api/v1/handovers/{h['id']}/notes",
        json={"title": "Late note", "content": "Forgot to mention."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert note_after.status_code == 409

    edit_after = client.patch(
        f"/api/v1/issues/{issue['id']}",
        json={"title": "Edited after submit"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert edit_after.status_code == 409


def test_not_found_and_self_deactivation_guards(client: TestClient) -> None:
    admin_token = _login(client, "admin@shiftpilot.io", "AdminPass123!")
    missing_id = str(uuid.uuid4())

    assert (
        client.get(
            f"/api/v1/handovers/{missing_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/issues/{missing_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 404
    )

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()
    self_deact = client.patch(
        f"/api/v1/users/{me['id']}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert self_deact.status_code == 400
