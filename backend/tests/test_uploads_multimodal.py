from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.services.csv_parser import parse_equipment_csv


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _create_draft_handover(client: TestClient, token: str) -> str:
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {token}"}).json()
    assert len(shifts) >= 3
    res = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"], "notes": "Night shift initial handover"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_incoming_supervisor_cannot_create_handover(client: TestClient) -> None:
    outgoing_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    shifts = client.get(
        "/api/v1/shifts", headers={"Authorization": f"Bearer {outgoing_token}"}
    ).json()

    incoming_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    res = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"]},
        headers={"Authorization": f"Bearer {incoming_token}"},
    )
    assert res.status_code == 403


def test_add_text_note_and_parse_csv(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_draft_handover(client, token)

    note_res = client.post(
        f"/api/v1/handovers/{handover_id}/notes",
        json={"title": "Line 1 Observation", "content": "Minor vibration on CONV-03."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert note_res.status_code == 201
    assert note_res.json()["processing_status"] == "completed"

    csv_content = (
        "equipment_id,timestamp,alert_code,machine_status,severity,message\n"
        "P-04,2026-12-03T02:15:00Z,HYD-402,Fault,High,Hydraulic pressure drop detected\n"
        ",,,,,\n"
    ).encode("utf-8")

    upload_res = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "csv"},
        files={"file": ("night_alerts.csv", csv_content, "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert upload_res.status_code == 201, upload_res.text
    file_id = upload_res.json()["id"]

    proc_res = client.post(
        f"/api/v1/handovers/{handover_id}/uploads/{file_id}/process",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert proc_res.status_code == 200, proc_res.text
    body = proc_res.json()
    assert body["processing_status"] == "completed"
    assert "P-04" in body["raw_extracted_text"]
    assert len(body["extraction_metadata"]["rows"]) == 1
    assert body["extraction_metadata"]["rows"][0]["alert_code"] == "HYD-402"


def test_file_validation_rejects_bad_extension_and_magic_bytes(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_draft_handover(client, token)

    bad_ext = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "logbook_image"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert bad_ext.status_code == 400

    fake_png = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "logbook_image"},
        files={"file": ("fake.png", b"not-a-real-png-header", "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert fake_png.status_code == 400
    assert "not a valid PNG" in fake_png.json()["detail"]


def test_audio_and_vision_processing_with_nexus_adapter(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_draft_handover(client, token)

    # Minimal valid WAV header (RIFF + WAVE)
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
    audio_up = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "audio"},
        files={"file": ("voice.wav", wav_bytes, "audio/wav")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert audio_up.status_code == 201
    audio_id = audio_up.json()["id"]

    # Without NEXUS_API_KEY configured, processing fails cleanly with 503
    monkeypatch.setattr(settings, "NEXUS_API_KEY", "")
    fail_res = client.post(
        f"/api/v1/handovers/{handover_id}/uploads/{audio_id}/process",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert fail_res.status_code == 503
    assert "NEXUS_API_KEY" in fail_res.json()["detail"]

    # With mocked Nexus AI adapter functions, processing succeeds
    monkeypatch.setattr(
        "app.api.v1.uploads.transcribe_audio_file",
        lambda _path: {
            "text": "Pump P-04 is leaking hydraulic oil.",
            "model": "whisper-1",
            "source_reference": "Audio transcription (voice.wav)",
        },
    )
    ok_audio = client.post(
        f"/api/v1/handovers/{handover_id}/uploads/{audio_id}/process",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok_audio.status_code == 200
    assert ok_audio.json()["raw_extracted_text"] == "Pump P-04 is leaking hydraulic oil."

    # Minimal valid PNG header
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    img_up = client.post(
        f"/api/v1/handovers/{handover_id}/uploads",
        data={"file_type": "logbook_image"},
        files={"file": ("logbook.png", png_bytes, "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert img_up.status_code == 201
    img_id = img_up.json()["id"]

    monkeypatch.setattr(
        "app.api.v1.uploads.extract_image_observations",
        lambda _path, _mime, image_kind="logbook_image": {
            "extracted_text": "Hydraulic leakage observed near pump P-04. [UNREADABLE] batch note.",
            "machine_ids": ["P-04"],
            "alarm_codes": [],
            "uncertain_segments": ["[UNREADABLE] batch note"],
            "confidence": 0.82,
            "model": "gpt-4o",
        },
    )
    ok_img = client.post(
        f"/api/v1/handovers/{handover_id}/uploads/{img_id}/process",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok_img.status_code == 200
    assert "[UNREADABLE]" in ok_img.json()["raw_extracted_text"]
    assert ok_img.json()["extraction_metadata"]["machine_ids"] == ["P-04"]


def test_csv_parser_handles_malformed_rows() -> None:
    raw = b"equipment_id,alert_code,message\nCNC-12,E-101,Spindle overheat\n,,\n"
    parsed = parse_equipment_csv(raw)
    assert len(parsed["rows"]) == 1
    assert parsed["rows"][0]["equipment_id"] == "CNC-12"
