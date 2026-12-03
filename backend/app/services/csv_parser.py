import csv
import io
from typing import Any


def parse_equipment_csv(raw_bytes: bytes) -> dict[str, Any]:
    """Deterministically parse an equipment alert CSV file.

    Extracts equipment identifiers, timestamps, alert codes, machine status,
    and alert descriptions while preserving row numbers for provenance.
    """
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1", errors="replace")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {
            "rows": [],
            "malformed_rows": [],
            "raw_text": "",
            "headers": [],
        }

    normalized_headers = [h.strip().lower() for h in reader.fieldnames if h is not None]
    parsed_rows: list[dict[str, Any]] = []
    malformed_rows: list[dict[str, Any]] = []
    summary_lines: list[str] = []

    for row_num, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines
        if not any(v and str(v).strip() for v in raw_row.values() if v is not None):
            continue

        norm = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else v)
            for k, v in raw_row.items()
        }

        equipment_id = (
            norm.get("equipment_id")
            or norm.get("machine_id")
            or norm.get("asset_code")
            or norm.get("asset_id")
            or norm.get("machine")
            or ""
        )
        timestamp = norm.get("timestamp") or norm.get("time") or norm.get("detected_at") or ""
        alert_code = norm.get("alert_code") or norm.get("code") or norm.get("fault_code") or ""
        machine_status = norm.get("machine_status") or norm.get("status") or ""
        message = (
            norm.get("message")
            or norm.get("description")
            or norm.get("alert_description")
            or norm.get("details")
            or ""
        )
        severity = norm.get("severity") or norm.get("level") or ""

        if not equipment_id and not alert_code and not message:
            malformed_rows.append({"row": row_num, "raw": norm, "reason": "Missing key alert fields"})
            continue

        entry = {
            "row": row_num,
            "source_reference": f"CSV row {row_num}",
            "equipment_id": equipment_id or None,
            "timestamp": timestamp or None,
            "alert_code": alert_code or None,
            "machine_status": machine_status or None,
            "severity": severity or None,
            "message": message or None,
        }
        parsed_rows.append(entry)
        summary_lines.append(
            f"[CSV row {row_num}] Equipment={equipment_id or 'UNKNOWN'} | "
            f"Time={timestamp or 'N/A'} | Code={alert_code or 'N/A'} | "
            f"Status={machine_status or 'N/A'} | Severity={severity or 'N/A'} | "
            f"Message={message or 'N/A'}"
        )

    return {
        "headers": normalized_headers,
        "rows": parsed_rows,
        "malformed_rows": malformed_rows,
        "raw_text": "\n".join(summary_lines),
    }
