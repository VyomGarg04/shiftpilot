from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import SystemSetting
from app.models.enums import IssueCategory, IssuePriority

DEFAULT_PRIORITY_MAP: dict[str, str] = {
    IssueCategory.SAFETY.value: IssuePriority.CRITICAL.value,
    IssueCategory.QUALITY_HOLD.value: IssuePriority.HIGH.value,
    IssueCategory.BREAKDOWN.value: IssuePriority.HIGH.value,
    IssueCategory.MAINTENANCE.value: IssuePriority.MEDIUM.value,
    IssueCategory.PRODUCTION_DELAY.value: IssuePriority.MEDIUM.value,
    IssueCategory.SCHEDULE_CHANGE.value: IssuePriority.LOW.value,
    IssueCategory.OTHER.value: IssuePriority.LOW.value,
}


def get_priority_rules(db: Session) -> dict[str, str]:
    """Load configurable priority rules from SystemSetting, falling back to defaults."""
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == "priority_rules"))
    rules = dict(DEFAULT_PRIORITY_MAP)
    if setting and isinstance(setting.value, dict):
        for cat, prio in setting.value.items():
            if cat in DEFAULT_PRIORITY_MAP and prio in {p.value for p in IssuePriority}:
                rules[cat] = prio
    # Mandatory safety invariant: Safety is ALWAYS Critical
    rules[IssueCategory.SAFETY.value] = IssuePriority.CRITICAL.value
    return rules


def classify_priority(db: Session, category: str) -> str:
    """Deterministically classify issue priority from category.

    AI-generated priorities are never allowed to override mandatory safety rules.
    """
    rules = get_priority_rules(db)
    if category == IssueCategory.SAFETY.value:
        return IssuePriority.CRITICAL.value
    return rules.get(category, IssuePriority.LOW.value)
