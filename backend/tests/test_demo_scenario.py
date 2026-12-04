from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_main_night_shift_demo_scenario_end_to_end(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reproduce the Section 9 Night Shift -> Morning Shift demonstration end-to-end."""
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    out_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    in_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {out_token}"}).json()
    night_shift = next(s for s in shifts if s["name"] == "Night")
    morning_shift = next(s for s in shifts if s["name"] == "Morning")

    # 1. Night-shift supervisor creates handover
    h_night = client.post(
        "/api/v1/handovers",
        json={"shift_id": night_shift["id"], "notes": "Night shift handover"},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    # Upload 1: Voice recording mentioning Pump P-04 leak
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
    up_audio = client.post(
        f"/api/v1/handovers/{h_night['id']}/uploads",
        data={"file_type": "audio"},
        files={"file": ("voice_p04.wav", wav_bytes, "audio/wav")},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    # Upload 2: Handwritten logbook photo mentioning same Pump P-04 leak & Batch 77 quality hold
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    up_img = client.post(
        f"/api/v1/handovers/{h_night['id']}/uploads",
        data={"file_type": "logbook_image"},
        files={"file": ("logbook.png", png_bytes, "image/png")},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    # Upload 3: Machine alert CSV containing CNC-12 fault
    csv_bytes = (
        b"equipment_id,timestamp,alert_code,machine_status,severity,message\n"
        b"CNC-12,2026-12-03T01:42:00Z,E-404,Fault,High,Spindle thermal overload trip\n"
    )
    up_csv = client.post(
        f"/api/v1/handovers/{h_night['id']}/uploads",
        data={"file_type": "csv"},
        files={"file": ("night_shift_alerts.csv", csv_bytes, "text/csv")},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    # Mock Nexus AI transcription & vision adapters for deterministic test execution
    monkeypatch.setattr(
        "app.api.v1.uploads.transcribe_audio_file",
        lambda _p: {
            "text": "Pump P-04 is leaking hydraulic oil.",
            "model": "whisper-1",
            "source_reference": "Audio transcription (voice_p04.wav)",
        },
    )
    monkeypatch.setattr(
        "app.api.v1.uploads.extract_image_observations",
        lambda _p, _m, image_kind="logbook_image": {
            "extracted_text": (
                "Hydraulic leakage observed near pump P-04. "
                "Quality hold placed on Batch 77 due to seal thickness variance."
            ),
            "machine_ids": ["P-04"],
            "alarm_codes": [],
            "uncertain_segments": [],
            "confidence": 0.92,
            "model": "gpt-4o",
        },
    )

    for fid in (up_audio["id"], up_img["id"], up_csv["id"]):
        proc = client.post(
            f"/api/v1/handovers/{h_night['id']}/uploads/{fid}/process",
            headers={"Authorization": f"Bearer {out_token}"},
        )
        assert proc.status_code == 200

    # Mock structured extractor for non-CSV text
    def _fake_extract(raw_text: str, source_type: str, filename: str):
        if source_type == "audio":
            return [
                {
                    "title": "Pump P-04 hydraulic oil leak",
                    "description": "Pump P-04 is leaking hydraulic oil.",
                    "machine_asset": "P-04",
                    "category": "Breakdown",
                    "source_reference": "Voice 00:05",
                    "raw_excerpt": raw_text,
                    "confidence": 0.95,
                    "uncertain_fields": [],
                }
            ]
        return [
            {
                "title": "Hydraulic leakage observed near pump P-04",
                "description": "Hydraulic leakage observed near pump P-04.",
                "machine_asset": "P-04",
                "category": "Breakdown",
                "source_reference": "Logbook line 4",
                "raw_excerpt": "Hydraulic leakage observed near pump P-04.",
                "confidence": 0.91,
                "uncertain_fields": [],
            },
            {
                "title": "Quality hold on Batch 77",
                "description": "Quality hold placed on Batch 77 due to seal thickness variance.",
                "machine_asset": "PACK-02",
                "category": "Quality Hold",
                "production_batch": "Batch 77",
                "source_reference": "Logbook line 5",
                "raw_excerpt": "Quality hold placed on Batch 77.",
                "confidence": 0.93,
                "uncertain_fields": [],
            },
        ]

    monkeypatch.setattr(
        "app.services.extraction_service.extract_issues_from_text",
        _fake_extract,
    )

    extracted = client.post(
        f"/api/v1/handovers/{h_night['id']}/extract",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    assert extracted.status_code == 200
    assert len(extracted.json()) == 4  # 1 audio + 2 logbook + 1 CSV fault

    # 2. Detect duplicates -> identifies the two Pump P-04 reports
    suggestions = client.post(
        f"/api/v1/handovers/{h_night['id']}/duplicates/detect",
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    assert len(suggestions) == 1
    sug = suggestions[0]
    confirm = client.post(
        f"/api/v1/duplicates/{sug['id']}/confirm",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    assert confirm.status_code == 200

    # Merged primary issue retains BOTH original source references
    primary = client.get(
        f"/api/v1/issues/{sug['primary_issue_id']}",
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    assert len(primary["sources"]) == 2

    # 3. Submit night shift handover
    sub = client.post(
        f"/api/v1/handovers/{h_night['id']}/submit",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "submitted"

    # 4. Morning shift handover carries over the 3 active unresolved issues (P-04, Batch 77, CNC-12)
    h_morning = client.post(
        "/api/v1/handovers",
        json={"shift_id": morning_shift["id"]},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    carried_issues = client.get(
        f"/api/v1/handovers/{h_morning['id']}/issues",
        headers={"Authorization": f"Bearer {in_token}"},
    ).json()
    assert len(carried_issues) == 3
    assert all(i["is_carried_over"] is True for i in carried_issues)
    assert any(i["production_batch"] == "Batch 77" for i in carried_issues)

    # 5. Incoming supervisor sees pending acknowledgements and acknowledges them
    pending = client.get(
        "/api/v1/acknowledgements/pending",
        headers={"Authorization": f"Bearer {in_token}"},
    ).json()
    assert len(pending) == 3  # All 3 are High priority (2 Breakdown, 1 Quality Hold)
    for ack in pending:
        res = client.post(
            f"/api/v1/issues/{ack['issue_id']}/acknowledge",
            json={"comments": "Reviewed on morning shift intake."},
            headers={"Authorization": f"Bearer {in_token}"},
        )
        assert res.status_code == 200
