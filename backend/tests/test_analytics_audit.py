from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_analytics_summary_and_audit_logs(client: TestClient) -> None:
    out_token = _login(client, "outgoing@shiftpilot.io", "Supervisor123!")
    in_token = _login(client, "incoming@shiftpilot.io", "Supervisor123!")
    shifts = client.get("/api/v1/shifts", headers={"Authorization": f"Bearer {out_token}"}).json()

    h1 = client.post(
        "/api/v1/handovers",
        json={"shift_id": shifts[2]["id"]},
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    safety = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Hydraulic oil spill safety hazard",
            "description": "Oil spill near P-04.",
            "machine_asset_raw": "P-04",
            "category": "Safety",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()
    maint = client.post(
        f"/api/v1/handovers/{h1['id']}/issues",
        json={
            "title": "Conveyor belt tension adjustment",
            "description": "Belt tension drift on CONV-03.",
            "machine_asset_raw": "CONV-03",
            "category": "Maintenance",
        },
        headers={"Authorization": f"Bearer {out_token}"},
    ).json()

    client.post(
        f"/api/v1/handovers/{h1['id']}/submit",
        headers={"Authorization": f"Bearer {out_token}"},
    )
    client.patch(
        f"/api/v1/issues/{maint['id']}/status",
        json={"status": "Resolved", "resolution_notes": "Belt re-tensioned."},
        headers={"Authorization": f"Bearer {in_token}"},
    )

    summary_res = client.get(
        "/api/v1/analytics/summary",
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    kpis = summary["kpis"]
    assert kpis["total_issues"] == 2
    assert kpis["open_issues"] == 1
    assert kpis["critical_issues"] == 1
    assert kpis["resolved_issues"] == 1
    assert kpis["pending_acknowledgements"] == 1
    assert len(summary["by_category"]) == 2
    assert len(summary["by_machine"]) == 2

    audit_res = client.get(
        f"/api/v1/audit-logs?entity_id={safety['id']}",
        headers={"Authorization": f"Bearer {in_token}"},
    )
    assert audit_res.status_code == 200
    actions = [entry["action"] for entry in audit_res.json()]
    assert "issue_created" in actions
