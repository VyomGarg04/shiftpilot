from datetime import UTC, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import (
    AcknowledgementStatus,
    HandoverStatus,
    IssuePriority,
    IssueStatus,
)
from app.models.handover import Handover
from app.models.issue import ExtractedIssue, IssueAcknowledgement, IssueStatusHistory
from app.services.audit import record_audit_log

MANDATORY_ACK_PRIORITIES = {IssuePriority.CRITICAL.value, IssuePriority.HIGH.value}


def create_pending_acknowledgements_for_handover(
    db: Session,
    *,
    handover: Handover,
) -> list[IssueAcknowledgement]:
    """Create pending acknowledgement records for all Critical and High issues in a handover."""
    issues = db.scalars(
        select(ExtractedIssue).where(
            ExtractedIssue.current_handover_id == handover.id,
            ExtractedIssue.priority.in_(MANDATORY_ACK_PRIORITIES),
            ExtractedIssue.status.notin_(
                [IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value]
            ),
        )
    ).all()

    created: list[IssueAcknowledgement] = []
    for issue in issues:
        existing = db.scalar(
            select(IssueAcknowledgement).where(
                IssueAcknowledgement.issue_id == issue.id,
                IssueAcknowledgement.handover_id == handover.id,
            )
        )
        if existing is None:
            ack = IssueAcknowledgement(
                issue_id=issue.id,
                handover_id=handover.id,
                status=AcknowledgementStatus.PENDING.value,
            )
            db.add(ack)
            created.append(ack)
    return created


def acknowledge_issue(
    db: Session,
    *,
    issue: ExtractedIssue,
    supervisor_id: uuid.UUID,
    comments: str | None = None,
) -> IssueAcknowledgement:
    """Explicitly acknowledge a Critical or High priority issue."""
    ack = db.scalar(
        select(IssueAcknowledgement).where(
            IssueAcknowledgement.issue_id == issue.id,
            IssueAcknowledgement.handover_id == issue.current_handover_id,
        )
    )
    now = datetime.now(UTC)
    if ack is None:
        ack = IssueAcknowledgement(
            issue_id=issue.id,
            handover_id=issue.current_handover_id,
            supervisor_id=supervisor_id,
            status=AcknowledgementStatus.ACKNOWLEDGED.value,
            comments=comments,
            acknowledged_at=now,
        )
        db.add(ack)
    else:
        ack.supervisor_id = supervisor_id
        ack.status = AcknowledgementStatus.ACKNOWLEDGED.value
        ack.comments = comments
        ack.acknowledged_at = now

    if issue.status == IssueStatus.OPEN.value:
        old_status = issue.status
        issue.status = IssueStatus.ACKNOWLEDGED.value
        db.add(
            IssueStatusHistory(
                issue_id=issue.id,
                old_status=old_status,
                new_status=IssueStatus.ACKNOWLEDGED.value,
                changed_by=supervisor_id,
                reason=comments or "Acknowledged by incoming supervisor",
            )
        )

    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_acknowledged",
        user_id=supervisor_id,
        details={
            "issue_code": issue.issue_code,
            "handover_id": str(issue.current_handover_id),
            "comments": comments,
        },
    )
    db.flush()

    # Check if all pending acknowledgements for this handover are now satisfied
    remaining_pending = db.scalar(
        select(IssueAcknowledgement.id).where(
            IssueAcknowledgement.handover_id == issue.current_handover_id,
            IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value,
        )
    )
    if remaining_pending is None:
        handover = db.scalar(
            select(Handover).where(Handover.id == issue.current_handover_id)
        )
        if handover and handover.status == HandoverStatus.SUBMITTED.value:
            handover.status = HandoverStatus.ACKNOWLEDGED.value
            handover.incoming_supervisor_id = supervisor_id

    db.commit()
    db.refresh(ack)
    return ack

