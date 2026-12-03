from fastapi.testclient import TestClient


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


def test_duplicate_detection_and_confirm_merge_preserves_sources(client: TestClient) -> None:
    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_handover(client, token)

    # Issue 1: Voice recording report of Pump P-04 hydraulic oil leak
    i1 = client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "Pump P-04 hydraulic oil leak",
            "description": "Pump P-04 is leaking hydraulic oil near main valve.",
            "machine_asset_raw": "P-04",
            "category": "Breakdown",
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    # Issue 2: Logbook report of same Pump P-04 hydraulic leakage
    i2 = client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "Hydraulic leakage observed near pump P-04",
            "description": "Hydraulic leakage observed near pump P-04 during inspection.",
            "machine_asset_raw": "P-04",
            "category": "Breakdown",
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    # Issue 3: Unrelated Quality Hold on Batch 77
    i3 = client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "Quality hold on Batch 77",
            "description": "Batch 77 placed on quality hold due to seal thickness variance.",
            "machine_asset_raw": "PACK-02",
            "category": "Quality Hold",
            "production_batch": "Batch 77",
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    detect_res = client.post(
        f"/api/v1/handovers/{handover_id}/duplicates/detect",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detect_res.status_code == 200, detect_res.text
    suggestions = detect_res.json()
    assert len(suggestions) == 1
    sug = suggestions[0]
    assert {sug["primary_issue_id"], sug["duplicate_issue_id"]} == {i1["id"], i2["id"]}
    assert i3["id"] not in {sug["primary_issue_id"], sug["duplicate_issue_id"]}
    assert sug["match_reasons"]["asset_match"] is True
    assert sug["status"] == "pending"

    confirm_res = client.post(
        f"/api/v1/duplicates/{sug['id']}/confirm",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "confirmed"

    # Primary issue now holds both source references; duplicate issue is Closed
    primary_detail = client.get(
        f"/api/v1/issues/{sug['primary_issue_id']}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert len(primary_detail["sources"]) == 2

    dup_detail = client.get(
        f"/api/v1/issues/{sug['duplicate_issue_id']}",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert dup_detail["status"] == "Closed"


def test_duplicate_rejection_keeps_both_issues_open(client: TestClient) -> None:
    token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    handover_id = _create_handover(client, token)

    client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "CNC-12 spindle vibration",
            "description": "CNC-12 spindle vibration high during roughing.",
            "machine_asset_raw": "CNC-12",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    client.post(
        f"/api/v1/handovers/{handover_id}/issues",
        json={
            "title": "CNC-12 spindle coolant vibration",
            "description": "CNC-12 spindle vibration noticed near coolant nozzle.",
            "machine_asset_raw": "CNC-12",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    suggestions = client.post(
        f"/api/v1/handovers/{handover_id}/duplicates/detect",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert len(suggestions) == 1
    sug_id = suggestions[0]["id"]

    rej = client.post(
        f"/api/v1/duplicates/{sug_id}/reject",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    issues = client.get(
        f"/api/v1/handovers/{handover_id}/issues",
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    assert all(i["status"] == "Open" for i in issues)


def test_admin_priority_rules_and_safety_invariant(client: TestClient) -> None:
    sup_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    admin_token = _login(client, "admin@shiftpilot.io", "AdminPass123!")

    # Non-admin cannot change priority rules
    forbidden = client.patch(
        "/api/v1/settings/priority-rules",
        json={"rules": {"Maintenance": "High"}},
        headers={"Authorization": f"Bearer {sup_token}"},
    )
    assert forbidden.status_code == 403

    # Admin cannot downgrade Safety below Critical
    invalid_safety = client.patch(
        "/api/v1/settings/priority-rules",
        json={"rules": {"Safety": "Low"}},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert invalid_safety.status_code == 400

    # Admin can update Maintenance -> High
    ok = client.patch(
        "/api/v1/settings/priority-rules",
        json={"rules": {"Maintenance": "High"}},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok.status_code == 200
    assert ok.json()["priority_rules"]["Maintenance"] == "High"
    assert ok.json()["priority_rules"]["Safety"] == "Critical"
