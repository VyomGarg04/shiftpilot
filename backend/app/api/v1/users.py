import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import Role, User
from app.models.enums import RoleName
from app.schemas.auth import RoleRead, UserRead
from app.schemas.user import UserRoleUpdateRequest, UserStatusUpdateRequest
from app.services.audit import record_audit_log

router = APIRouter(prefix="/users", tags=["Users & Roles"])


@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RoleRead]:
    """List all configured application roles."""
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    return [RoleRead.model_validate(r) for r in roles]


@router.get("", response_model=list[UserRead])
def list_users(
    _: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    """List all registered users (Admin only)."""
    users = db.scalars(
        select(User).options(joinedload(User.role)).order_by(User.created_at.desc())
    ).all()
    return [UserRead.model_validate(u) for u in users]


@router.patch("/{user_id}/role", response_model=UserRead)
def update_user_role(
    user_id: uuid.UUID,
    payload: UserRoleUpdateRequest,
    admin_user: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> UserRead:
    """Update a user's assigned role (Admin only)."""
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    target_role = db.scalar(select(Role).where(Role.name == payload.role_name.value))
    if target_role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role '{payload.role_name.value}' not found.",
        )

    old_role_name = user.role.name if user.role else None
    user.role_id = target_role.id
    db.flush()

    record_audit_log(
        db,
        entity_type="user",
        entity_id=user.id,
        action="user_role_updated",
        user_id=admin_user.id,
        details={"old_role": old_role_name, "new_role": target_role.name},
    )
    db.commit()
    db.refresh(user)
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user.id))
    return UserRead.model_validate(user)


@router.patch("/{user_id}/status", response_model=UserRead)
def update_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdateRequest,
    admin_user: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> UserRead:
    """Activate or deactivate a user account (Admin only)."""
    if user_id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot deactivate their own account.",
        )

    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    old_status = user.is_active
    user.is_active = payload.is_active
    db.flush()

    record_audit_log(
        db,
        entity_type="user",
        entity_id=user.id,
        action="user_status_updated",
        user_id=admin_user.id,
        details={"old_is_active": old_status, "new_is_active": payload.is_active},
    )
    db.commit()
    db.refresh(user)
    return UserRead.model_validate(user)
