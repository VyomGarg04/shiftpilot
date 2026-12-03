from datetime import UTC, datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai.client import AIConfigurationError, AIInferenceError
from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import AcknowledgementStatus, HandoverStatus, IssueStatus, RoleName
from app.models.handover import Handover
from app.models.issue import (
    ExtractedIssue,
    IssueAcknowledgement,
    IssueAssignment,
    IssueComment,
    IssueSource,
    IssueStatusHistory,
)
from app.schemas.issue import (
    ExtractedIssueRead,
    IssueAcknowledgementRead,
    IssueAcknowledgeRequest,
    IssueAssignmentRead,
    IssueAssignRequest,
    IssueCommentCreateRequest,
    IssueCommentRead,
    IssueCreateManualRequest,
    IssueStatusUpdateRequest,
    IssueUpdateRequest,
    PendingAcknowledgementRead,
)
from app.services.acknowledgement import acknowledge_issue
from app.services.audit import record_audit_log
from app.services.carryover import compute_unresolved_hours
from app.services.extraction_service import (
    _next_issue_code,
    _resolve_machine,
    extract_issues_for_handover,
)
from app.services.priority import classify_priority

router = APIRouter(tags=["Issues & Extraction"])


def _serialize_issue(issue: ExtractedIssue) -> ExtractedIssueRead:
    data = ExtractedIssueRead.model_validate(issue)
    data.unresolved_hours = compute_unresolved_hours(issue)
    return data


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
    return [_serialize_issue(i) for i in loaded]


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
    return [_serialize_issue(i) for i in issues]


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
    return _serialize_issue(_get_issue_or_404(db, issue.id))


@router.get("/issues", response_model=list[ExtractedIssueRead])
def list_all_issues(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    carried_over: bool | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExtractedIssueRead]:
    """List issues across shifts with optional filters."""
    stmt = (
        select(ExtractedIssue)
        .options(*_issue_load_options())
        .order_by(ExtractedIssue.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(ExtractedIssue.status == status_filter)
    if priority:
        stmt = stmt.where(ExtractedIssue.priority == priority)
    if category:
        stmt = stmt.where(ExtractedIssue.category == category)
    if carried_over is not None:
        stmt = stmt.where(ExtractedIssue.is_carried_over == carried_over)

    issues = db.scalars(stmt).unique().all()
    return [_serialize_issue(i) for i in issues]


@router.get("/acknowledgements/pending", response_model=list[PendingAcknowledgementRead])
def list_pending_acknowledgements(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PendingAcknowledgementRead]:
    """List all pending Critical/High acknowledgements prominently for incoming supervisors."""
    acks = db.scalars(
        select(IssueAcknowledgement)
        .options(joinedload(IssueAcknowledgement.issue))
        .where(IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value)
        .order_by(IssueAcknowledgement.created_at.desc())
    ).all()
    results: list[PendingAcknowledgementRead] = []
    for ack in acks:
        if ack.issue is None:
            continue
        results.append(
            PendingAcknowledgementRead(
                id=ack.id,
                issue_id=ack.issue_id,
                handover_id=ack.handover_id,
                status=ack.status,
                issue_code=ack.issue.issue_code,
                title=ack.issue.title,
                category=ack.issue.category,
                priority=ack.issue.priority,
                machine_asset_raw=ack.issue.machine_asset_raw,
                created_at=ack.created_at,
            )
        )
    return results


@router.post("/issues/{issue_id}/acknowledge", response_model=IssueAcknowledgementRead)
def acknowledge_critical_or_high_issue(
    issue_id: uuid.UUID,
    payload: IssueAcknowledgeRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> IssueAcknowledgementRead:
    """Incoming supervisor explicitly acknowledges a Critical or High issue."""
    issue = _get_issue_or_404(db, issue_id)
    ack = acknowledge_issue(
        db,
        issue=issue,
        supervisor_id=incoming_user.id,
        comments=payload.comments,
    )
    return IssueAcknowledgementRead.model_validate(ack)


@router.post(
    "/issues/{issue_id}/assign",
    response_model=IssueAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_issue_to_technician(
    issue_id: uuid.UUID,
    payload: IssueAssignRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> IssueAssignmentRead:
    """Assign an issue to a technician or owner (Incoming Supervisor or Admin)."""
    issue = _get_issue_or_404(db, issue_id)
    for existing in issue.assignments:
        if existing.is_active:
            existing.is_active = False

    assignment = IssueAssignment(
        issue_id=issue.id,
        assigned_to_name=payload.assigned_to_name.strip(),
        assigned_by=incoming_user.id,
        is_active=True,
    )
    db.add(assignment)
    db.flush()

    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_assigned",
        user_id=incoming_user.id,
        details={
            "issue_code": issue.issue_code,
            "assigned_to": assignment.assigned_to_name,
        },
    )
    db.commit()
    db.refresh(assignment)
    return IssueAssignmentRead.model_validate(assignment)


@router.post(
    "/issues/{issue_id}/comments",
    response_model=IssueCommentRead,
    status_code=status.HTTP_201_CREATED,
)
def add_issue_comment(
    issue_id: uuid.UUID,
    payload: IssueCommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssueCommentRead:
    """Add a progress update or comment to an issue."""
    issue = _get_issue_or_404(db, issue_id)
    comment = IssueComment(
        issue_id=issue.id,
        user_id=current_user.id,
        comment=payload.comment.strip(),
    )
    db.add(comment)
    db.flush()

    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_commented",
        user_id=current_user.id,
        details={"issue_code": issue.issue_code, "comment_id": str(comment.id)},
    )
    db.commit()
    db.refresh(comment)
    return IssueCommentRead.model_validate(comment)


@router.patch("/issues/{issue_id}/status", response_model=ExtractedIssueRead)
def update_issue_status(
    issue_id: uuid.UUID,
    payload: IssueStatusUpdateRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> ExtractedIssueRead:
    """Update issue status or resolve it with an explanation (Incoming Supervisor / Admin)."""
    issue = _get_issue_or_404(db, issue_id)

    if payload.status in {IssueStatus.RESOLVED, IssueStatus.CLOSED}:
        notes = (payload.resolution_notes or "").strip()
        if not notes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Resolution notes are required when resolving or closing an issue.",
            )
        pending_ack = db.scalar(
            select(IssueAcknowledgement).where(
                IssueAcknowledgement.issue_id == issue.id,
                IssueAcknowledgement.handover_id == issue.current_handover_id,
                IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value,
            )
        )
        if pending_ack is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Critical/High issue must be acknowledged before it can be resolved.",
            )
        issue.resolution_notes = notes
        issue.resolved_at = datetime.now(UTC)

    old_status = issue.status
    issue.status = payload.status.value
    db.add(
        IssueStatusHistory(
            issue_id=issue.id,
            old_status=old_status,
            new_status=issue.status,
            changed_by=incoming_user.id,
            reason=payload.reason or payload.resolution_notes,
        )
    )

    action = (
        "issue_resolved"
        if payload.status in {IssueStatus.RESOLVED, IssueStatus.CLOSED}
        else "issue_status_updated"
    )
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action=action,
        user_id=incoming_user.id,
        details={
            "issue_code": issue.issue_code,
            "old_status": old_status,
            "new_status": issue.status,
            "reason": payload.reason,
            "resolution_notes": payload.resolution_notes,
        },
    )
    db.commit()
    return _serialize_issue(_get_issue_or_404(db, issue.id))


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
    return _serialize_issue(_get_issue_or_404(db, issue.id))


@router.get("/issues", response_model=list[ExtractedIssueRead])
def list_all_issues(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    carried_over: bool | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExtractedIssueRead]:
    """List issues across shifts with optional filters."""
    stmt = (
        select(ExtractedIssue)
        .options(*_issue_load_options())
        .order_by(ExtractedIssue.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(ExtractedIssue.status == status_filter)
    if priority:
        stmt = stmt.where(ExtractedIssue.priority == priority)
    if category:
        stmt = stmt.where(ExtractedIssue.category == category)
    if carried_over is not None:
        stmt = stmt.where(ExtractedIssue.is_carried_over == carried_over)

    issues = db.scalars(stmt).unique().all()
    return [_serialize_issue(i) for i in issues]


@router.get("/acknowledgements/pending", response_model=list[PendingAcknowledgementRead])
def list_pending_acknowledgements(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PendingAcknowledgementRead]:
    """List all pending Critical/High acknowledgements prominently for incoming supervisors."""
    acks = db.scalars(
        select(IssueAcknowledgement)
        .options(joinedload(IssueAcknowledgement.issue))
        .where(IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value)
        .order_by(IssueAcknowledgement.created_at.desc())
    ).all()
    results: list[PendingAcknowledgementRead] = []
    for ack in acks:
        if ack.issue is None:
            continue
        results.append(
            PendingAcknowledgementRead(
                id=ack.id,
                issue_id=ack.issue_id,
                handover_id=ack.handover_id,
                status=ack.status,
                issue_code=ack.issue.issue_code,
                title=ack.issue.title,
                category=ack.issue.category,
                priority=ack.issue.priority,
                machine_asset_raw=ack.issue.machine_asset_raw,
                created_at=ack.created_at,
            )
        )
    return results


@router.post("/issues/{issue_id}/acknowledge", response_model=IssueAcknowledgementRead)
def acknowledge_critical_or_high_issue(
    issue_id: uuid.UUID,
    payload: IssueAcknowledgeRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> IssueAcknowledgementRead:
    """Incoming supervisor explicitly acknowledges a Critical or High issue."""
    issue = _get_issue_or_404(db, issue_id)
    ack = acknowledge_issue(
        db,
        issue=issue,
        supervisor_id=incoming_user.id,
        comments=payload.comments,
    )
    return IssueAcknowledgementRead.model_validate(ack)


@router.post(
    "/issues/{issue_id}/assign",
    response_model=IssueAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_issue_to_technician(
    issue_id: uuid.UUID,
    payload: IssueAssignRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> IssueAssignmentRead:
    """Assign an issue to a technician or owner (Incoming Supervisor or Admin)."""
    issue = _get_issue_or_404(db, issue_id)
    for existing in issue.assignments:
        if existing.is_active:
            existing.is_active = False

    assignment = IssueAssignment(
        issue_id=issue.id,
        assigned_to_name=payload.assigned_to_name.strip(),
        assigned_by=incoming_user.id,
        is_active=True,
    )
    db.add(assignment)
    db.flush()

    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_assigned",
        user_id=incoming_user.id,
        details={
            "issue_code": issue.issue_code,
            "assigned_to": assignment.assigned_to_name,
        },
    )
    db.commit()
    db.refresh(assignment)
    return IssueAssignmentRead.model_validate(assignment)


@router.post(
    "/issues/{issue_id}/comments",
    response_model=IssueCommentRead,
    status_code=status.HTTP_201_CREATED,
)
def add_issue_comment(
    issue_id: uuid.UUID,
    payload: IssueCommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssueCommentRead:
    """Add a progress update or comment to an issue."""
    issue = _get_issue_or_404(db, issue_id)
    comment = IssueComment(
        issue_id=issue.id,
        user_id=current_user.id,
        comment=payload.comment.strip(),
    )
    db.add(comment)
    db.flush()

    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action="issue_commented",
        user_id=current_user.id,
        details={"issue_code": issue.issue_code, "comment_id": str(comment.id)},
    )
    db.commit()
    db.refresh(comment)
    return IssueCommentRead.model_validate(comment)


@router.patch("/issues/{issue_id}/status", response_model=ExtractedIssueRead)
def update_issue_status(
    issue_id: uuid.UUID,
    payload: IssueStatusUpdateRequest,
    incoming_user: User = Depends(
        require_roles(RoleName.INCOMING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> ExtractedIssueRead:
    """Update issue status or resolve it with an explanation (Incoming Supervisor / Admin)."""
    issue = _get_issue_or_404(db, issue_id)

    if payload.status in {IssueStatus.RESOLVED, IssueStatus.CLOSED}:
        notes = (payload.resolution_notes or "").strip()
        if not notes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Resolution notes are required when resolving or closing an issue.",
            )
        pending_ack = db.scalar(
            select(IssueAcknowledgement).where(
                IssueAcknowledgement.issue_id == issue.id,
                IssueAcknowledgement.handover_id == issue.current_handover_id,
                IssueAcknowledgement.status == AcknowledgementStatus.PENDING.value,
            )
        )
        if pending_ack is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Critical/High issue must be acknowledged before it can be resolved.",
            )
        issue.resolution_notes = notes
        issue.resolved_at = datetime.now(UTC)

    old_status = issue.status
    issue.status = payload.status.value
    db.add(
        IssueStatusHistory(
            issue_id=issue.id,
            old_status=old_status,
            new_status=issue.status,
            changed_by=incoming_user.id,
            reason=payload.reason or payload.resolution_notes,
        )
    )

    action = (
        "issue_resolved"
        if payload.status in {IssueStatus.RESOLVED, IssueStatus.CLOSED}
        else "issue_status_updated"
    )
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=issue.id,
        action=action,
        user_id=incoming_user.id,
        details={
            "issue_code": issue.issue_code,
            "old_status": old_status,
            "new_status": issue.status,
            "reason": payload.reason,
            "resolution_notes": payload.resolution_notes,
        },
    )
    db.commit()
    return _serialize_issue(_get_issue_or_404(db, issue.id))
