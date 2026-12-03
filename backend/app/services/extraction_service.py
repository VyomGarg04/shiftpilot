from datetime import UTC, datetime
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.extractor import extract_issues_from_text
from app.models.enums import FileType, HandoverStatus, IssueCategory, IssueStatus
from app.models.factory import Machine
from app.models.handover import Handover, UploadedFile
from app.models.issue import ExtractedIssue, IssueSource, IssueStatusHistory
from app.services.audit import record_audit_log
from app.services.priority import classify_priority

VALID_CATEGORY_MAP = {c.value.lower(): c.value for c in IssueCategory}


def _next_issue_code(db: Session) -> str:
    year = datetime.now(UTC).year
    count = db.scalar(select(func.count(ExtractedIssue.id))) or 0
    return f"ISS-{year}-{count + 1:04d}"


def _resolve_machine(db: Session, asset_raw: str | None) -> Machine | None:
    if not asset_raw:
        return None
    cleaned = asset_raw.strip()
    if not cleaned:
        return None
    return db.scalar(select(Machine).where(func.lower(Machine.asset_code) == cleaned.lower()))


def _normalize_category(raw_category: str | None) -> tuple[str, bool]:
    if not raw_category:
        return IssueCategory.OTHER.value, True
    matched = VALID_CATEGORY_MAP.get(raw_category.strip().lower())
    if matched:
        return matched, False
    return IssueCategory.OTHER.value, True


def _parse_iso_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        cleaned = value.strip().replace("Z", "+00:00")
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def _csv_row_to_candidate(row: dict[str, Any], filename: str) -> dict[str, Any]:
    """Deterministically convert a parsed CSV alert row into an issue candidate."""
    equip = row.get("equipment_id")
    code = row.get("alert_code")
    status = (row.get("machine_status") or "").lower()
    msg = row.get("message") or f"Equipment alert {code or ''}".strip()
    sev = (row.get("severity") or "").lower()

    if "safety" in msg.lower() or "safety" in sev:
        category = IssueCategory.SAFETY.value
    elif "quality" in msg.lower() or "hold" in msg.lower():
        category = IssueCategory.QUALITY_HOLD.value
    elif "maint" in msg.lower():
        category = IssueCategory.MAINTENANCE.value
    elif "delay" in msg.lower():
        category = IssueCategory.PRODUCTION_DELAY.value
    elif "fault" in status or "error" in status or "down" in status or code:
        category = IssueCategory.BREAKDOWN.value
    else:
        category = IssueCategory.OTHER.value

    title_parts = [p for p in [equip, code, msg[:60]] if p]
    title = " - ".join(title_parts)[:250] or f"Equipment alert from {filename}"

    uncertain_fields: list[str] = []
    if not equip:
        uncertain_fields.append("machine_asset")

    return {
        "title": title,
        "description": (
            f"{msg} (Alert code: {code or 'N/A'}, Machine status: {row.get('machine_status') or 'N/A'}, "
            f"Severity: {row.get('severity') or 'N/A'})"
        ),
        "machine_asset": equip,
        "category": category,
        "production_batch": None,
        "detection_timestamp": row.get("timestamp"),
        "source_reference": row.get("source_reference") or f"CSV ({filename})",
        "raw_excerpt": f"{equip or 'UNKNOWN'} | {code or 'N/A'} | {msg}",
        "confidence": 0.95 if equip else 0.7,
        "uncertain_fields": uncertain_fields,
    }


def extract_issues_for_handover(
    db: Session,
    *,
    handover: Handover,
    user_id: uuid.UUID,
    file_id: uuid.UUID | None = None,
) -> list[ExtractedIssue]:
    """Extract structured issues from processed UploadedFile records in a handover."""
    stmt = select(UploadedFile).where(
        UploadedFile.handover_id == handover.id,
        UploadedFile.processing_status == "completed",
    )
    if file_id is not None:
        stmt = stmt.where(UploadedFile.id == file_id)

    files = db.scalars(stmt.order_by(UploadedFile.created_at.asc())).all()
    created_issues: list[ExtractedIssue] = []

    for uf in files:
        # Skip files that already produced issue_sources to avoid duplicate extraction runs
        existing_source = db.scalar(
            select(IssueSource.id).where(IssueSource.uploaded_file_id == uf.id).limit(1)
        )
        if existing_source is not None:
            continue

        candidates: list[dict[str, Any]] = []
        if uf.file_type == FileType.CSV.value:
            rows = (uf.extraction_metadata or {}).get("rows", [])
            candidates = [_csv_row_to_candidate(r, uf.original_filename) for r in rows]
        else:
            if uf.raw_extracted_text:
                candidates = extract_issues_from_text(
                    uf.raw_extracted_text,
                    source_type=uf.file_type,
                    filename=uf.original_filename,
                )

        for cand in candidates:
            raw_cat = cand.get("category")
            category, cat_uncertain = _normalize_category(raw_cat)
            priority = classify_priority(db, category)

            machine_raw = cand.get("machine_asset")
            machine = _resolve_machine(db, machine_raw)

            uncertain_fields = list(cand.get("uncertain_fields") or [])
            if cat_uncertain and "category" not in uncertain_fields:
                uncertain_fields.append("category")

            confidence = float(cand.get("confidence", 0.85))
            is_uncertain = bool(uncertain_fields) or confidence < 0.75

            issue = ExtractedIssue(
                issue_code=_next_issue_code(db),
                origin_handover_id=handover.id,
                current_handover_id=handover.id,
                origin_shift_id=handover.shift_id,
                machine_id=machine.id if machine else None,
                machine_asset_raw=machine.asset_code if machine else machine_raw,
                title=str(cand.get("title") or "Operational Issue")[:255],
                description=str(cand.get("description") or uf.raw_extracted_text or ""),
                category=category,
                priority=priority,
                status=IssueStatus.OPEN.value,
                production_batch=cand.get("production_batch"),
                detection_timestamp=_parse_iso_timestamp(cand.get("detection_timestamp")),
                confidence_score=confidence,
                is_uncertain=is_uncertain,
                uncertain_fields=uncertain_fields,
            )
            db.add(issue)
            db.flush()

            source = IssueSource(
                issue_id=issue.id,
                uploaded_file_id=uf.id,
                source_type=uf.file_type,
                source_reference=str(
                    cand.get("source_reference") or uf.original_filename
                )[:255],
                raw_excerpt=cand.get("raw_excerpt") or (uf.raw_extracted_text or "")[:500],
            )
            db.add(source)

            history = IssueStatusHistory(
                issue_id=issue.id,
                old_status=None,
                new_status=IssueStatus.OPEN.value,
                changed_by=user_id,
                reason="Extracted from handover input",
            )
            db.add(history)

            record_audit_log(
                db,
                entity_type="issue",
                entity_id=issue.id,
                action="issue_created",
                user_id=user_id,
                details={
                    "issue_code": issue.issue_code,
                    "category": issue.category,
                    "priority": issue.priority,
                    "source_file": uf.original_filename,
                },
            )
            created_issues.append(issue)

    if handover.status == HandoverStatus.DRAFT.value and created_issues:
        handover.status = HandoverStatus.IN_REVIEW.value

    db.commit()
    for issue in created_issues:
        db.refresh(issue)
    return created_issues
