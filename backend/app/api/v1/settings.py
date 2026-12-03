from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.audit import SystemSetting
from app.models.auth import User
from app.models.enums import IssueCategory, IssuePriority, RoleName
from app.schemas.duplicate import DuplicateConfigUpdateRequest, PriorityRulesUpdateRequest
from app.services.audit import record_audit_log
from app.services.duplicate_detector import get_duplicate_config
from app.services.priority import get_priority_rules

router = APIRouter(prefix="/settings", tags=["System Settings"])


@router.get("")
def get_settings_endpoint(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return configurable deterministic priority rules and duplicate detection settings."""
    return {
        "priority_rules": get_priority_rules(db),
        "duplicate_config": get_duplicate_config(db),
    }


@router.patch("/priority-rules")
def update_priority_rules(
    payload: PriorityRulesUpdateRequest,
    admin_user: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Update category-to-priority mapping (Admin only; Safety must remain Critical)."""
    if (
        IssueCategory.SAFETY in payload.rules
        and payload.rules[IssueCategory.SAFETY] != IssuePriority.CRITICAL
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Safety issues must always remain Critical priority.",
        )

    merged = get_priority_rules(db)
    for cat, prio in payload.rules.items():
        merged[cat.value] = prio.value
    merged[IssueCategory.SAFETY.value] = IssuePriority.CRITICAL.value

    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == "priority_rules"))
    if setting is None:
        setting = SystemSetting(
            key="priority_rules",
            value=merged,
            description="Deterministic category-to-priority mapping",
            updated_by=admin_user.id,
        )
        db.add(setting)
    else:
        setting.value = merged
        setting.updated_by = admin_user.id

    db.flush()
    record_audit_log(
        db,
        entity_type="system_setting",
        entity_id=setting.id,
        action="priority_rules_updated",
        user_id=admin_user.id,
        details={"rules": merged},
    )
    db.commit()
    return {"priority_rules": merged}


@router.patch("/duplicate-config")
def update_duplicate_config(
    payload: DuplicateConfigUpdateRequest,
    admin_user: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Update duplicate detection time window and similarity threshold (Admin only)."""
    cfg = payload.model_dump()
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == "duplicate_config"))
    if setting is None:
        setting = SystemSetting(
            key="duplicate_config",
            value=cfg,
            description="Duplicate detection thresholds",
            updated_by=admin_user.id,
        )
        db.add(setting)
    else:
        setting.value = cfg
        setting.updated_by = admin_user.id

    db.flush()
    record_audit_log(
        db,
        entity_type="system_setting",
        entity_id=setting.id,
        action="duplicate_config_updated",
        user_id=admin_user.id,
        details=cfg,
    )
    db.commit()
    return {"duplicate_config": cfg}
