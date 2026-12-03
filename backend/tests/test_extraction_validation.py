from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _create_handover(client: TestClient, token: str) -> str:
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {token}"}).json()
    res = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_csv_extraction_links_machine_and_preserves_row_source(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_handover(client, token)

    csv_bytes = (
        b"equipment_id,timestamp,alert_code,machine_status,severity,message\n"
        b"P-04,2026-12-03T02:15:00Z,HYD-402,Fault,High,Hydraulic pressure drop detected\n"
    )
    up = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "csv"},
        files={"file": ("alerts.csv", csv_bytes, "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    file_id = up.json()["id"]
    client.post(
        f"/api/v1/handovers/{handover_id}/uploads/{file_id}/process",
        headers={"Authorization": f"Bearer {token}"},
    )

    ext = client.post(
        f"/api/v1/handovers/{handover_id}/extract",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ext.status_code == 200, ext.text
    issues = ext.json()
    assert len(issues) == 1
    issue = issues[0]
    assert issue["machine_id"] is not None
    assert issue["machine_asset_raw"] == "P-04"
    assert issue["category"] == "Breakdown"
    assert issue["priority"] == "High"
    assert issue["sources"][0]["source_reference"] == "CSV row 2"


def test_ai_extraction_flags_uncertainty_and_enforces_safety_priority(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_handover(client, token)

    note = client.post(
        f"/api/v1/handovers/{handover_id}/notes",
        json={
            "title": "Logbook Transcription",
            "content": "Oil spill hazard near P-04. Quality hold on Batch [UNREADABLE].",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert note.status_code == 201

    monkeypatch.setattr(
        "app.services.extraction_service.extract_issues_from_text",
        lambda _text, source_type, filename: [
            {
                "title": "Hydraulic oil spill safety hazard near P-04",
                "description": "Slip hazard due to oil spill near pump P-04.",
                "machine_asset": "P-04",
                "category": "Safety",
                "priority": "Low",  # Even if AI suggests Low, deterministic rule enforces Critical
                "production_batch": None,
                "detection_timestamp": None,
                "source_reference": "Note line 1",
                "raw_excerpt": "Oil spill hazard near P-04.",
                "confidence": 0.94,
                "uncertain_fields": [],
            },
            {
                "title": "Quality hold on Batch [UNREADABLE]",
                "description": "Quality hold placed, batch number unclear.",
                "machine_asset": None,
                "category": "Quality Hold",
                "production_batch": "[UNREADABLE]",
                "detection_timestamp": None,
                "source_reference": "Note line 2",
                "raw_excerpt": "Quality hold on Batch [UNREADABLE].",
                "confidence": 0.62,
                "uncertain_fields": ["production_batch"],
            },
        ],
    )

    ext = client.post(
        f"/api/v1/handovers/{handover_id}/extract",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ext.status_code == 200
    issues = ext.json()
    assert len(issues) == 2

    safety_issue = next(i for i in issues if i["category"] == "Safety")
    assert safety_issue["priority"] == "Critical"
    assert safety_issue["is_uncertain"] is False

    qh_issue = next(i for i in issues if i["category"] == "Quality Hold")
    assert qh_issue["priority"] == "High"
    assert qh_issue["is_uncertain"] is True
    assert "production_batch" in qh_issue["uncertain_fields"]


def test_outgoing_supervisor_can_edit_and_verify_extracted_issue(
    client: TestClient,
) -> None:
    outgoing_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    incoming_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    handover_id = _create_handover(client, outgoing_token)

    created = client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "Pump P-04 minor leak",
            "description": "Observed hydraulic leak at seal.",
            "machine_asset_raw": "P-04",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {outgoing_token}"},
    )
    assert created.status_code == 201
    issue_id = created.json()["id"]
    assert created.json()["priority"] == "Medium"

    # Incoming supervisor cannot edit extracted issues during outgoing review
    forbidden = client.patch(
        f"/api/v1/issues/{issue_id}",
        json={"category": "Safety"},
        headers={"Authorization": f"Bearer {incoming_token}"},
    )
    assert forbidden.status_code == 403

    # Outgoing supervisor updates category to Safety -> priority deterministically becomes Critical
    updated = client.patch(
        f"/api/v1/issues/{issue_id}",
        json={"category": "Safety", "production_batch": "Batch 77", "mark_verified": True},
        headers={"Authorization": f"Bearer {outgoing_token}"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["category"] == "Safety"
    assert body["priority"] == "Critical"
    assert body["production_batch"] == "Batch 77"
    assert body["is_uncertain"] is False
