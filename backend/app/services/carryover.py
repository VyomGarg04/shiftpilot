from datetime import UTC, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import IssueStatus
from app.models.handover import Handover
from app.models.issue import ExtractedIssue
from app.services.audit import record_audit_log


def carry_over_unresolved_issues(
    db: Session,
    *,
    target_handover: Handover,
    user_id: uuid.UUID,
) -> list[ExtractedIssue]:
    """Carry unresolved issues from prior handovers into target_handover without duplicating."""
    unresolved = db.scalars(
        select(ExtractedIssue)
        .where(
            ExtractedIssue.current_handover_id != target_handover.id,
            ExtractedIssue.status.notin_(
                [IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value]
            ),
        )
        .order_by(ExtractedIssue.created_at.asc())
    ).all()

    carried: list[ExtractedIssue] = []
    for issue in unresolved:
        from_handover_id = issue.current_handover_id
        issue.current_handover_id = target_handover.id
        issue.is_carried_over = True
        issue.carried_over_count += 1

        record_audit_log(
            db,
            entity_type="issue",
            entity_id=issue.id,
            action="issue_carried_over",
            user_id=user_id,
            details={
                "issue_code": issue.issue_code,
                "from_handover_id": str(from_handover_id),
                "to_handover_id": str(target_handover.id),
                "origin_shift_id": str(issue.origin_shift_id),
                "carried_over_count": issue.carried_over_count,
            },
        )
        carried.append(issue)

    return carried


def compute_unresolved_hours(issue: ExtractedIssue) -> float:
    """Calculate how many hours an issue has remained unresolved."""
    end_time = issue.resolved_at or datetime.now(UTC)
    start_time = issue.detection_timestamp or issue.created_at
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=UTC)
    if end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=UTC)
    delta = end_time - start_time
    return round(max(0.0, delta.total_seconds() / 3600.0), 2)

