from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.auth import User
from app.models.factory import Machine, Shift
from app.schemas.handover import MachineRead, ShiftRead

router = APIRouter(tags=["Shifts & Assets"])


@router.get("/shifts", response_model=list[ShiftRead])
def list_shifts(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShiftRead]:
    """List available production shifts."""
    shifts = db.scalars(
        select(Shift).order_by(Shift.shift_date.desc(), Shift.start_time.asc())
    ).all()
    return [ShiftRead.model_validate(s) for s in shifts]


@router.get("/machines", response_model=list[MachineRead])
def list_machines(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MachineRead]:
    """List registered factory machines/assets."""
    machines = db.scalars(select(Machine).order_by(Machine.asset_code.asc())).all()
    return [MachineRead.model_validate(m) for m in machines]
