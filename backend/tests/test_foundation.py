import app.models  # noqa: F401
from fastapi.testclient import TestClient

from app.db.base import Base
from app.main import app


def test_all_tables_registered_in_metadata() -> None:
    expected_tables = {
        "roles",
        "users",
        "factories",
        "production_lines",
        "machines",
        "shifts",
        "handovers",
        "uploaded_files",
        "extracted_issues",
        "issue_sources",
        "duplicate_suggestions",
        "issue_assignments",
        "issue_acknowledgements",
        "issue_comments",
        "issue_status_history",
        "audit_logs",
        "system_settings",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "SHIFT PILOT"
