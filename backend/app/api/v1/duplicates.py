import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import DuplicateStatus, RoleName
from app.models.handover import Handover
from app.models.issue import DuplicateSuggestion, ExtractedIssue
from app.schemas.duplicate import DuplicateSuggestionRead
from app.services.duplicate_detector import (
    confirm_duplicate_suggestion,
    detect_duplicates_for_handover,
    reject_duplicate_suggestion,
)

router = APIRouter(tags=["Duplicate Detection"])


def _load_handover_suggestions(
    db: Session, handover_id: uuid.UUID
) -> list[DuplicateSuggestion]:
    issue_ids = db.scalars(
        select(ExtractedIssue.id).where(ExtractedIssue.current_handover_id == handover_id)
    ).all()
    if not issue_ids:
        return []
    return list(
        db.scalars(
            select(DuplicateSuggestion)
            .options(
                joinedload(DuplicateSuggestion.primary_issue),
                joinedload(DuplicateSuggestion.duplicate_issue),
            )
            .where(DuplicateSuggestion.primary_issue_id.in_(issue_ids))
            .order_by(DuplicateSuggestion.similarity_score.desc())
        ).all()
    )


@router.post(
    "/handovers/{handover_id}/duplicates/detect",
    response_model=list[DuplicateSuggestionRead],
)
def run_duplicate_detection(
    handover_id: uuid.UUID,
    _: User = Depends(require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> list[DuplicateSuggestionRead]:
    """Detect potential duplicate issues within a handover across multimodal sources."""
    handover = db.scalar(select(Handover).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")

    detect_duplicates_for_handover(db, handover_id=handover_id)
    suggestions = _load_handover_suggestions(db, handover_id)
    return [DuplicateSuggestionRead.model_validate(s) for s in suggestions]


@router.get(
    "/handovers/{handover_id}/duplicates",
    response_model=list[DuplicateSuggestionRead],
)
def list_duplicate_suggestions(
    handover_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DuplicateSuggestionRead]:
    """List duplicate suggestions for a handover."""
    handover = db.scalar(select(Handover.id).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")
    suggestions = _load_handover_suggestions(db, handover_id)
    return [DuplicateSuggestionRead.model_validate(s) for s in suggestions]


@router.post(
    "/duplicates/{suggestion_id}/confirm",
    response_model=DuplicateSuggestionRead,
)
def confirm_duplicate(
    suggestion_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> DuplicateSuggestionRead:
    """Confirm a duplicate match and merge all source references onto the primary issue."""
    suggestion = db.scalar(
        select(DuplicateSuggestion)
        .options(
            joinedload(DuplicateSuggestion.primary_issue),
            joinedload(DuplicateSuggestion.duplicate_issue),
        )
        .where(DuplicateSuggestion.id == suggestion_id)
    )
    if suggestion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Duplicate suggestion not found."
        )
    if suggestion.status != DuplicateStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate suggestion has already been {suggestion.status}.",
        )

    updated = confirm_duplicate_suggestion(
        db, suggestion=suggestion, reviewer_id=current_user.id
    )
    return DuplicateSuggestionRead.model_validate(updated)


@router.post(
    "/duplicates/{suggestion_id}/reject",
    response_model=DuplicateSuggestionRead,
)
def reject_duplicate(
    suggestion_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> DuplicateSuggestionRead:
    """Reject a duplicate suggestion, keeping both issues separate."""
    suggestion = db.scalar(
        select(DuplicateSuggestion)
        .options(
            joinedload(DuplicateSuggestion.primary_issue),
            joinedload(DuplicateSuggestion.duplicate_issue),
        )
        .where(DuplicateSuggestion.id == suggestion_id)
    )
    if suggestion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Duplicate suggestion not found."
        )
    if suggestion.status != DuplicateStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate suggestion has already been {suggestion.status}.",
        )

    updated = reject_duplicate_suggestion(
        db, suggestion=suggestion, reviewer_id=current_user.id
    )
    return DuplicateSuggestionRead.model_validate(updated)
