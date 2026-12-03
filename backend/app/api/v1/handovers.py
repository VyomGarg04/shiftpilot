import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import HandoverStatus, RoleName
from app.models.factory import Shift
from app.models.handover import Handover
from app.schemas.handover import HandoverCreateRequest, HandoverRead
from app.services.audit import record_audit_log

router = APIRouter(prefix="/handovers", tags=["Handovers"])


@router.post("", response_model=HandoverRead, status_code=status.HTTP_201_CREATED)
def create_handover(
    payload: HandoverCreateRequest,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> HandoverRead:
    """Create a new draft shift handover (Outgoing Supervisor or Admin)."""
    shift = db.scalar(select(Shift).where(Shift.id == payload.shift_id))
    if shift is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specified shift was not found.",
        )

    handover = Handover(
        shift_id=shift.id,
        outgoing_supervisor_id=current_user.id,
        status=HandoverStatus.DRAFT.value,
        notes=payload.notes,
    )
    db.add(handover)
    db.flush()

    record_audit_log(
        db,
        entity_type="handover",
        entity_id=handover.id,
        action="handover_created",
        user_id=current_user.id,
        details={"shift_id": str(shift.id), "shift_name": shift.name},
    )
    db.commit()

    loaded = db.scalar(
        select(Handover)
        .options(joinedload(Handover.shift), joinedload(Handover.uploaded_files))
        .where(Handover.id == handover.id)
    )
    return HandoverRead.model_validate(loaded)


@router.get("", response_model=list[HandoverRead])
def list_handovers(
    status_filter: str | None = Query(default=None, alias="status"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HandoverRead]:
    """List shift handovers, optionally filtered by status."""
    stmt = (
        select(Handover)
        .options(joinedload(Handover.shift), joinedload(Handover.uploaded_files))
        .order_by(Handover.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Handover.status == status_filter)
    handovers = db.scalars(stmt).unique().all()
    return [HandoverRead.model_validate(h) for h in handovers]


@router.get("/latest", response_model=HandoverRead)
def get_latest_handover(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HandoverRead:
    """Return the latest submitted or acknowledged handover."""
    stmt = (
        select(Handover)
        .options(joinedload(Handover.shift), joinedload(Handover.uploaded_files))
        .where(
            Handover.status.in_(
                [HandoverStatus.SUBMITTED.value, HandoverStatus.ACKNOWLEDGED.value]
            )
        )
        .order_by(Handover.submitted_at.desc(), Handover.created_at.desc())
    )
    handover = db.scalars(stmt).first()
    if handover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No submitted handover found.",
        )
    return HandoverRead.model_validate(handover)


@router.get("/{handover_id}", response_model=HandoverRead)
def get_handover(
    handover_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HandoverRead:
    """Retrieve a specific handover with its shift and uploaded files."""
    handover = db.scalar(
        select(Handover)
        .options(joinedload(Handover.shift), joinedload(Handover.uploaded_files))
        .where(Handover.id == handover_id)
    )
    if handover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Handover not found.",
        )
    return HandoverRead.model_validate(handover)
