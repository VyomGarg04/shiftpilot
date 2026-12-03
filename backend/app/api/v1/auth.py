from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.limiter import limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.auth import Role, User
from app.models.enums import RoleName
from app.models.factory import Factory
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.services.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def register(
    request: Request,
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new supervisor account (admin role cannot be self-assigned)."""
    if payload.role_name == RoleName.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be self-registered.",
        )

    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = db.scalar(select(Role).where(Role.name == payload.role_name.value))
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role '{payload.role_name.value}' is not configured.",
        )

    if payload.factory_id is not None:
        factory = db.scalar(select(Factory).where(Factory.id == payload.factory_id))
        if factory is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified factory was not found.",
            )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        factory_id=payload.factory_id,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        entity_type="user",
        entity_id=user.id,
        action="user_registered",
        user_id=user.id,
        details={"email": user.email, "role": role.name},
    )
    db.commit()

    user_with_role = db.scalar(
        select(User).options(joinedload(User.role)).where(User.id == user.id)
    )
    token = create_access_token(user.id, user.email, role.name)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user_with_role))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("20/minute")
def login(
    request: Request,
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email and password and receive a JWT access token."""
    user = db.scalar(
        select(User)
        .options(joinedload(User.role))
        .where(User.email == payload.email.lower())
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    record_audit_log(
        db,
        entity_type="user",
        entity_id=user.id,
        action="user_logged_in",
        user_id=user.id,
        details={"email": user.email, "role": user.role.name},
    )
    db.commit()

    token = create_access_token(user.id, user.email, user.role.name)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the currently authenticated user's profile and role."""
    return UserRead.model_validate(current_user)
