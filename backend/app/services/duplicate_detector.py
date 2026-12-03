from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
import re
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.similarity import compute_semantic_similarity
from app.models.audit import SystemSetting
from app.models.enums import DuplicateStatus, IssueStatus
from app.models.issue import DuplicateSuggestion, ExtractedIssue, IssueSource
from app.services.audit import record_audit_log

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "in", "on", "at", "near",
    "to", "for", "of", "and", "or", "with", "observed", "detected", "reported",
    "issue", "problem", "minor", "major",
}

DEFAULT_DUPLICATE_SETTINGS = {
    "time_window_hours": 12,
    "min_similarity_threshold": 0.45,
    "use_ai_semantic_similarity": True,
}


def get_duplicate_config(db: Session) -> dict[str, Any]:
    """Load duplicate detection thresholds from SystemSetting."""
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == "duplicate_config"))
    cfg = dict(DEFAULT_DUPLICATE_SETTINGS)
    if setting and isinstance(setting.value, dict):
        cfg.update(setting.value)
    return cfg


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    # Simple stem-like normalization for common manufacturing terms (leak/leaking/leakage -> leak)
    normalized: set[str] = set()
    for w in words:
        if w in STOPWORDS or len(w) <= 1:
            continue
        if w.startswith("leak"):
            normalized.add("leak")
        else:
            normalized.add(w)
    return normalized


def _text_similarity(a: ExtractedIssue, b: ExtractedIssue) -> float:
    text_a = f"{a.title} {a.description}"
    text_b = f"{b.title} {b.description}"
    tokens_a = _tokenize(text_a)
    tokens_b = _tokenize(text_b)
    jaccard = (len(tokens_a & tokens_b) / len(tokens_a | tokens_b)) if (tokens_a | tokens_b) else 0.0
    seq_ratio = SequenceMatcher(None, text_a.lower(), text_b.lower()).ratio()
    return round(0.65 * jaccard + 0.35 * seq_ratio, 4)


def _asset_matches(a: ExtractedIssue, b: ExtractedIssue) -> bool:
    if a.machine_id and b.machine_id and a.machine_id == b.machine_id:
        return True
    if a.machine_asset_raw and b.machine_asset_raw:
        return a.machine_asset_raw.strip().lower() == b.machine_asset_raw.strip().lower()
    return False


def _within_time_window(a: ExtractedIssue, b: ExtractedIssue, window_hours: int) -> bool:
    t1 = a.detection_timestamp or a.created_at
    t2 = b.detection_timestamp or b.created_at
    if t1 is None or t2 is None:
        return True
    if t1.tzinfo is None:
        t1 = t1.replace(tzinfo=UTC)
    if t2.tzinfo is None:
        t2 = t2.replace(tzinfo=UTC)
    return abs(t1 - t2) <= timedelta(hours=window_hours)


def detect_duplicates_for_handover(
    db: Session,
    *,
    handover_id: uuid.UUID,
) -> list[DuplicateSuggestion]:
    """Scan open/active issues in a handover for potential duplicates across sources."""
    cfg = get_duplicate_config(db)
    window_hours = int(cfg.get("time_window_hours", 12))
    threshold = float(cfg.get("min_similarity_threshold", 0.45))
    use_ai = bool(cfg.get("use_ai_semantic_similarity", True))

    issues = db.scalars(
        select(ExtractedIssue)
        .where(
            ExtractedIssue.current_handover_id == handover_id,
            ExtractedIssue.status != IssueStatus.CLOSED.value,
        )
        .order_by(ExtractedIssue.created_at.asc())
    ).all()

    suggestions: list[DuplicateSuggestion] = []
    for idx, primary in enumerate(issues):
        for candidate in issues[idx + 1 :]:
            existing = db.scalar(
                select(DuplicateSuggestion).where(
                    (
                        (DuplicateSuggestion.primary_issue_id == primary.id)
                        & (DuplicateSuggestion.duplicate_issue_id == candidate.id)
                    )
                    | (
                        (DuplicateSuggestion.primary_issue_id == candidate.id)
                        & (DuplicateSuggestion.duplicate_issue_id == primary.id)
                    )
                )
            )
            if existing is not None:
                continue

            asset_match = _asset_matches(primary, candidate)
            cat_match = primary.category == candidate.category
            time_ok = _within_time_window(primary, candidate, window_hours)
            if not time_ok:
                continue

            text_sim = _text_similarity(primary, candidate)
            score = (
                (0.35 if asset_match else 0.0)
                + (0.15 if cat_match else 0.0)
                + (0.50 * text_sim)
            )

            semantic_sim: float | None = None
            if use_ai and (asset_match or text_sim >= 0.25):
                semantic_sim = compute_semantic_similarity(
                    f"{primary.title}: {primary.description}",
                    f"{candidate.title}: {candidate.description}",
                )
                if semantic_sim is not None:
                    score = 0.70 * score + 0.30 * semantic_sim

            score = round(min(1.0, score), 4)
            if score >= threshold:
                suggestion = DuplicateSuggestion(
                    primary_issue_id=primary.id,
                    duplicate_issue_id=candidate.id,
                    similarity_score=score,
                    match_reasons={
                        "asset_match": asset_match,
                        "category_match": cat_match,
                        "text_similarity": text_sim,
                        "within_time_window": time_ok,
                        "time_window_hours": window_hours,
                        "semantic_similarity": semantic_sim,
                    },
                    status=DuplicateStatus.PENDING.value,
                )
                db.add(suggestion)
                suggestions.append(suggestion)

    db.commit()
    for s in suggestions:
        db.refresh(s)
    return suggestions


def confirm_duplicate_suggestion(
    db: Session,
    *,
    suggestion: DuplicateSuggestion,
    reviewer_id: uuid.UUID,
) -> DuplicateSuggestion:
    """Confirm a duplicate match: merge all sources into primary_issue without discarding evidence."""
    primary = db.scalar(
        select(ExtractedIssue)
        .options(selectinload(ExtractedIssue.sources))
        .where(ExtractedIssue.id == suggestion.primary_issue_id)
    )
    duplicate = db.scalar(
        select(ExtractedIssue)
        .options(selectinload(ExtractedIssue.sources))
        .where(ExtractedIssue.id == suggestion.duplicate_issue_id)
    )
    if primary is None or duplicate is None:
        raise ValueError("Referenced issues not found.")

    moved_refs: list[str] = []
    for src in list(duplicate.sources):
        src.issue_id = primary.id
        moved_refs.append(src.source_reference)

    if duplicate.description and duplicate.description not in primary.description:
        primary.description = (
            f"{primary.description}\n\n[Merged from {duplicate.issue_code}]: "
            f"{duplicate.description}"
        )

    duplicate.status = IssueStatus.CLOSED.value
    duplicate.resolution_notes = f"Merged as duplicate into {primary.issue_code}"
    duplicate.resolved_at = datetime.now(UTC)

    suggestion.status = DuplicateStatus.CONFIRMED.value
    suggestion.reviewed_by = reviewer_id
    suggestion.reviewed_at = datetime.now(UTC)

    record_audit_log(
        db,
        entity_type="duplicate_suggestion",
        entity_id=suggestion.id,
        action="duplicate_confirmed",
        user_id=reviewer_id,
        details={
            "primary_issue_id": str(primary.id),
            "primary_issue_code": primary.issue_code,
            "duplicate_issue_id": str(duplicate.id),
            "duplicate_issue_code": duplicate.issue_code,
            "moved_sources": moved_refs,
        },
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion


def reject_duplicate_suggestion(
    db: Session,
    *,
    suggestion: DuplicateSuggestion,
    reviewer_id: uuid.UUID,
) -> DuplicateSuggestion:
    """Reject a duplicate suggestion, keeping both issues independent."""
    suggestion.status = DuplicateStatus.REJECTED.value
    suggestion.reviewed_by = reviewer_id
    suggestion.reviewed_at = datetime.now(UTC)

    record_audit_log(
        db,
        entity_type="duplicate_suggestion",
        entity_id=suggestion.id,
        action="duplicate_rejected",
        user_id=reviewer_id,
        details={
            "primary_issue_id": str(suggestion.primary_issue_id),
            "duplicate_issue_id": str(suggestion.duplicate_issue_id),
        },
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion
