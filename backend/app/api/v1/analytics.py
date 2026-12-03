import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.enums import AcknowledgementStatus, IssuePriority, IssueStatus
from app.models.factory import Shift
from app.models.issue import ExtractedIssue, IssueAcknowledgement

router = APIRouter(tags=["Analytics & Audit"])


@router.get("/analytics/summary")
def get_analytics_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return operational analytics KPIs and grouped distributions."""
    issues = db.scalars(select(ExtractedIssue)).all()
    active_issues = [
        i
        for i in issues
        if not (i.resolution_notes or "").startswith("Merged as duplicate into")
    ]

    total_issues = len(active_issues)
    open_issues = sum(
        1
        for i in active_issues
        if i.status not in {IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value}
    )
    critical_issues = sum(
        1
        for i in active_issues
        if i.priority == IssuePriority.CRITICAL.value
        and i.status not in {IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value}
    )
    resolved_issues = sum(
        1
        for i in active_issues
        if i.status in {IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value}
    )
    carried_over_issues = sum(
        1
        for i in active_issues
        if i.is_carried_over
        and i.status not in {IssueStatus.RESOLVED.value, IssueStatus.CLOSED.value}
    )
    pending_acknowledgements = (
        db.scalar(
            select(func.count(IssueAcknowledgement.id)).where(
                IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value
            )
        )
        or 0
    )

    cat_counts: dict[str, int] = {}
    prio_counts: dict[str, int] = {}
    machine_counts: dict[str, int] = {}
    shift_id_counts: dict[uuid.UUID, int] = {}

    for i in active_issues:
        cat_counts[i.category] = cat_counts.get(i.category, 0) + 1
        prio_counts[i.priority] = prio_counts.get(i.priority, 0) + 1
        asset = i.machine_asset_raw or "Unassigned"
        machine_counts[asset] = machine_counts.get(asset, 0) + 1
        shift_id_counts[i.origin_shift_id] = shift_id_counts.get(i.origin_shift_id, 0) + 1

    shifts = {s.id: s for s in db.scalars(select(Shift)).all()}
    shift_trends = [
        {
            "shift": f"{shifts[sid].name} ({shifts[sid].shift_date.isoformat()})"
            if sid in shifts
            else str(sid),
            "count": count,
        }
        for sid, count in shift_id_counts.items()
    ]

    return {
        "kpis": {
            "total_issues": total_issues,
            "open_issues": open_issues,
            "critical_issues": critical_issues,
            "resolved_issues": resolved_issues,
            "carried_over_issues": carried_over_issues,
            "pending_acknowledgements": pending_acknowledgements,
        },
        "by_category": [{"category": k, "count": v} for k, v in sorted(cat_counts.items())],
        "by_priority": [{"priority": k, "count": v} for k, v in sorted(prio_counts.items())],
        "by_shift": shift_trends,
        "by_machine": [
            {"machine": k, "count": v}
            for k, v in sorted(machine_counts.items(), key=lambda item: item[1], reverse=True)
        ],
    }


@router.get("/audit-logs")
def list_audit_logs(
    entity_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Return chronological audit trail entries."""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)

    logs = db.scalars(stmt).all()
    users = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    return [
        {
            "id": str(log.id),
            "entity_type": log.entity_type,
            "entity_id": str(log.entity_id),
            "action": log.action,
            "user_id": str(log.user_id) if log.user_id else None,
            "user_name": users.get(log.user_id, "System") if log.user_id else "System",
            "details": log.details or {},
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
