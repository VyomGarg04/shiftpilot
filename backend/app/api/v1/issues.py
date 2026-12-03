import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.client import AIConfigurationError, AIInferenceError
from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import HandoverStatus, IssueStatus, RoleName
from app.models.handover import Handover
from app.models.issue import ExtractedIssue, IssueSource, IssueStatusHistory
from app.schemas.issue import (
    ExtractedIssueRead,
    IssueCreateManualRequest,
    IssueUpdateRequest,
)
from app.services.audit import record_audit_log
from app.services.extraction_service import (
    _next_issue_code,
    _resolve_machine,
    extract_issues_for_handover,
)
from app.services.priority import classify_priority

router = APIRouter(tags=["Issues & Extraction"])


def _issue_load_options():
    return (
        selectinload(ExtractedIssue.sources),
        selectinload(ExtractedIssue.comments),
        selectinload(ExtractedIssue.status_history),
        selectinload(ExtractedIssue.assignments),
        selectinload(ExtractedIssue.acknowledgements),
    )


def _get_issue_or_404(db: Session, issue_id: uuid.UUID) -> ExtractedIssue:
    issue = db.scalar(
        select(ExtractedIssue)
        .options(*_issue_load_options())
        .where(ExtractedIssue.id == issue_id)
    )
    if issue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")
    return issue


@router.post(
    "/handovers/{handover_id}/extract",
    response_model=list[ExtractedIssueRead],
)
def run_issue_extraction(
    handover_id: uuid.UUID,
    file_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> list[ExtractedIssueRead]:
    """Extract structured issues from completed multimodal inputs in a handover."""
    handover = db.scalar(select(Handover).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")
    if handover.status in {HandoverStatus.SUBMITTED.value, HandoverStatus.ACKNOWLEDGED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot extract issues into an already submitted handover.",
        )

    try:
        issues = extract_issues_for_handover(
            db,
            handover=handover,
            user_id=current_user.id,
            file_id=file_id,
        )
    except (AIConfigurationError, AIInferenceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    ids = [i.id for i in issues]
    if not ids:
        return []
    loaded = db.scalars(
        select(ExtractedIssue)
        .options(*_issue_load_options())
        .where(ExtractedIssue.id.in_(ids))
        .order_by(ExtractedIssue.created_at.asc())
    ).all()
    return [ExtractedIssueRead.model_validate(i) for i in loaded]


@router.get("/handovers/{handover_id}/issues", response_model=list[ExtractedIssueRead])
def list_handover_issues(
    handover_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExtractedIssueRead]:
    """List all issues associated with a handover (extracted + carried over)."""
    handover = db.scalar(select(Handover.id).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")

    issues = db.scalars(
        select(ExtractedIssue)
        .options(*_issue_load_options())
        .where(ExtractedIssue.current_handover_id == handover_id)
        .order_by(ExtractedIssue.created_at.asc())
    ).all()
    return [ExtractedIssueRead.model_validate(i) for i in issues]


@router.post(
    "/handovers/{handover_id}/issues",
    response_model=ExtractedIssueRead,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_issue(
    handover_id: uuid.UUID,
    payload: IssueCreateManualRequest,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> ExtractedIssueRead:
    """Manually create a structured issue inside an editable handover."""
    handover = db.scalar(select(Handover).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")
    if handover.status in {HandoverStatus.SUBMITTED.value, HandoverStatus.ACKNOWLEDGED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot add issues to an already submitted handover.",
        )

    machine = _resolve_machine(db, payload.machine_asset_raw)
    priority = classify_priority(db, payload.category.value)

    issue = ExtractedIssue(
        issue_code=_next_issue_code(db),
        origin_handover_id=handover.id,
        current_handover_id=handover.id,
        origin_shift_id=handover.shift_id,
        machine_id=machine.id if machine else None,
        machine_asset_raw=machine.asset_code if machine else payload.machine_asset_raw,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.value,
        priority=priority,
        status=IssueStatus.OPEN.value,
        production_batch=payload.production_batch,
        detection_timestamp=payload.detection_timestamp,
        confidence_score=1.0,
        is_uncertain=False,
        uncertain_fields=[],
    )
    db.add(issue)
    db.flush()

    db.add(
        IssueSource(
            issue_id=issue.id,
            uploaded_file_id=None,
            source_type="manual_entry",
            source_reference="Supervisor manual entry",
            raw_excerpt=payload.description.strip()[:500],
        )
    )
    db.add(
        IssueStatusHistory(
            issue_id=issue.id,
            old_status=None,
            new_status=IssueStatus.OPEN.value,
            changed_by=current_user.id,
            reason="Manually created during handover review",
        )
    )
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_created",
        user_id=current_user.id,
        details={"issue_code": issue.issue_code, "category": issue.category, "priority": priority},
    )
    db.commit()
    return ExtractedIssueRead.model_validate(_get_issue_or_404(db, issue.id))


@router.get("/issues/{issue_id}", response_model=ExtractedIssueRead)
def get_issue_detail(
    issue_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractedIssueRead:
    """Retrieve complete issue details including sources, history, comments, and acks."""
    return ExtractedIssueRead.model_validate(_get_issue_or_404(db, issue_id))


@router.patch("/issues/{issue_id}", response_model=ExtractedIssueRead)
def update_extracted_issue(
    issue_id: uuid.UUID,
    payload: IssueUpdateRequest,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> ExtractedIssueRead:
    """Allow Outgoing Supervisor (or Admin) to edit extracted issue fields before submission."""
    issue = _get_issue_or_404(db, issue_id)
    handover = db.scalar(select(Handover).where(Handover.id == issue.current_handover_id))
    if handover and handover.status in {
        HandoverStatus.SUBMITTED.value,
        HandoverStatus.ACKNOWLEDGED.value,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot edit extracted issues after handover submission.",
        )

    changes: dict[str, dict[str, object]] = {}

    if payload.title is not None and payload.title.strip() != issue.title:
        changes["title"] = {"old": issue.title, "new": payload.title.strip()}
        issue.title = payload.title.strip()

    if payload.description is not None and payload.description.strip() != issue.description:
        changes["description"] = {"old": issue.description, "new": payload.description.strip()}
        issue.description = payload.description.strip()

    if payload.machine_asset_raw is not None:
        machine = _resolve_machine(db, payload.machine_asset_raw)
        new_raw = machine.asset_code if machine else payload.machine_asset_raw
        if new_raw != issue.machine_asset_raw:
            changes["machine_asset_raw"] = {"old": issue.machine_asset_raw, "new": new_raw}
        issue.machine_id = machine.id if machine else None
        issue.machine_asset_raw = new_raw

    if payload.production_batch is not None and payload.production_batch != issue.production_batch:
        changes["production_batch"] = {
            "old": issue.production_batch,
            "new": payload.production_batch,
        }
        issue.production_batch = payload.production_batch

    if payload.detection_timestamp is not None:
        issue.detection_timestamp = payload.detection_timestamp

    if payload.category is not None and payload.category.value != issue.category:
        old_cat = issue.category
        old_prio = issue.priority
        issue.category = payload.category.value
        new_prio = classify_priority(db, issue.category)
        issue.priority = new_prio
        changes["category"] = {"old": old_cat, "new": issue.category}
        if new_prio != old_prio:
            changes["priority"] = {"old": old_prio, "new": new_prio}
            record_audit_log(
                db,
                entity_type="issue",
                entity_id=issue.id,
                action="priority_changed",
                user_id=current_user.id,
                details={"old_priority": old_prio, "new_priority": new_prio, "reason": "category_edit"},
            )

    if payload.mark_verified:
        issue.is_uncertain = False
        issue.uncertain_fields = []
        issue.confidence_score = 1.0
        changes["verified"] = {"old": False, "new": True}

    if changes:
        record_audit_log(
            db,
            entity_type="issue",
            entity_id=issue.id,
            action="issue_edited",
            user_id=current_user.id,
            details=changes,
        )

    db.commit()
    return ExtractedIssueRead.model_validate(_get_issue_or_404(db, issue.id))
