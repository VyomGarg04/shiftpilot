from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_submit_handover_acknowledgement_assign_comment_and_resolve(client: TestClient) -> None:
    out_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    in_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {out_token}"}).json()

    # Outgoing creates Night shift handover with 1 Critical (Safety) and 1 Low (Schedule Change)
    h1 = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[2]["id"]},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    safety_issue = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Exposed hydraulic hose near P-04",
            "description": "High-pressure hydraulic spray hazard on P-04.",
            "machine_asset_raw": "P-04",
            "category": "Safety",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    sched_issue = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Shift changeover order swap",
            "description": "Batch 80 moved to afternoon run.",
            "category": "Schedule Change",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    # Submit handover -> creates pending acknowledgement ONLY for Critical/High issues
    sub = client.post(
        f"/api/v1/handovers/{h1['id']}/submit",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "submitted"

    pending = client.get(
        "/api/v1/acknowledgements/pending",
        headers={"Authorization": f"Bearer {in_token}"},
    ).json()
    assert len(pending) == 1
    assert pending[0]["issue_id"] == safety_issue["id"]

    # Cannot resolve a Critical issue before acknowledging it
    premature_resolve = client.patch(
        f"/api/v1/issues/{safety_issue['id']}/status",
        json={"status": "Resolved", "resolution_notes": "Fixed"},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert premature_resolve.status_code == 409

    # Incoming supervisor acknowledges the Critical safety issue
    ack = client.post(
        f"/api/v1/issues/{safety_issue['id']}/acknowledge",
        json={"comments": "Dispatching safety & maintenance team immediately."},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    # Handover transitions to acknowledged once all Critical/High issues are acknowledged
    h1_after = client.get(
        f"/api/v1/handovers/{h1['id']}",
        headers={"Authorization": f"Bearer {in_token}"},
    ).json()
    assert h1_after["status"] == "acknowledged"

    # Assign technician & add comment
    assign = client.post(
        f"/api/v1/issues/{safety_issue['id']}/assign",
        json={"assigned_to_name": "Tech J. Kowalski"},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert assign.status_code == 201

    comment = client.post(
        f"/api/v1/issues/{safety_issue['id']}/comments",
        json={"comment": "Replaced damaged hose and pressure-tested."},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert comment.status_code == 201

    # Resolving without resolution_notes is rejected
    no_notes = client.patch(
        f"/api/v1/issues/{safety_issue['id']}/status",
        json={"status": "Resolved"},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert no_notes.status_code == 400

    # Resolving with resolution_notes succeeds
    resolved = client.patch(
        f"/api/v1/issues/{safety_issue['id']}/status",
        json={"status": "Resolved", "resolution_notes": "Hose replaced; zero leaks."},
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "Resolved"
    assert sched_issue["id"] != safety_issue["id"]


def test_shift_to_shift_carryover_preserves_id_history_and_no_duplicates(
    client: TestClient,
) -> None:
    out_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    in_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {out_token}"}).json()

    # Shift 1 (Night): 1 unresolved Quality Hold (Batch 77) + 1 Resolved issue
    h1 = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[2]["id"]},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    qh = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Quality hold on Batch 77",
            "description": "Batch 77 held pending lab sign-off.",
            "category": "Quality Hold",
            "production_batch": "Batch 77",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    resolved_issue = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Minor sensor recalibration",
            "description": "Sensor recalibrated.",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    client.post(
        f"/api/v1/issues/{qh['id']}/comments",
        json={"comment": "Lab sample sent at 04:30."},
        headers={"Authorization": f"Bearer {out_token}"},
    )
    client.post(
        f"/api/v1/handovers/{h1['id']}/submit",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    # Resolve the Maintenance issue
    client.patch(
        f"/api/v1/issues/{resolved_issue['id']}/status",
        json={"status": "Resolved", "resolution_notes": "Recalibrated."},
        headers={"Authorization": f"Bearer {in_token}"},
    )

    # Shift 2 (Morning): Create new handover -> carries over ONLY unresolved Batch 77
    h2 = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[0]["id"]},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    h2_issues = client.get(
        f"/api/v1/handovers/{h2['id']}/issues",
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    assert len(h2_issues) == 1
    carried = h2_issues[0]
    assert carried["id"] == qh["id"]
    assert carried["issue_code"] == qh["issue_code"]
    assert carried["origin_shift_id"] == shifts[2]["id"]
    assert carried["is_carried_over"] is True
    assert carried["carried_over_count"] == 1
    assert carried["unresolved_hours"] >= 0.0
    assert len(carried["comments"]) == 1
    assert carried["comments"][0]["comment"] == "Lab sample sent at 04:30."

    # Verify no duplicate record was created globally
    all_issues = client.get(
        "/api/v1/issues",
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    assert len(all_issues) == 2

