import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import AcknowledgementStatus, DuplicateStatus, IssueStatus


class ExtractedIssue(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Structured production issue extracted from multimodal inputs or carried over."""

    __tablename__ = "extracted_issues"

    issue_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    origin_handover_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("handovers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    current_handover_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("handovers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    origin_shift_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    machine_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("machines.id", ondelete="SET NULL"), nullable=True, index=True
    )
    machine_asset_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(32), default=IssueStatus.OPEN.value, nullable=False, index=True
    )
    production_batch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detection_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_uncertain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uncertain_fields: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    is_carried_over: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    carried_over_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    origin_handover: Mapped["Handover"] = relationship(foreign_keys=[origin_handover_id])
    current_handover: Mapped["Handover"] = relationship(foreign_keys=[current_handover_id])
    origin_shift: Mapped["Shift"] = relationship(foreign_keys=[origin_shift_id])
    machine: Mapped[Optional["Machine"]] = relationship(foreign_keys=[machine_id])

    sources: Mapped[list["IssueSource"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["IssueAssignment"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    acknowledgements: Mapped[list["IssueAcknowledgement"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    comments: Mapped[list["IssueComment"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    status_history: Mapped[list["IssueStatusHistory"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )


class IssueSource(Base, UUIDPrimaryKeyMixin):
    """Source evidence reference linking an issue to an uploaded file/recording/note."""

    __tablename__ = "issue_sources"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_file_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("uploaded_files.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    issue: Mapped["ExtractedIssue"] = relationship(back_populates="sources")
    uploaded_file: Mapped[Optional["UploadedFile"]] = relationship(back_populates="issue_sources")


class DuplicateSuggestion(Base, UUIDPrimaryKeyMixin):
    """Candidate duplicate pair detected across multimodal sources."""

    __tablename__ = "duplicate_suggestions"

    primary_issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    duplicate_issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    match_reasons: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=DuplicateStatus.PENDING.value, nullable=False, index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    primary_issue: Mapped["ExtractedIssue"] = relationship(foreign_keys=[primary_issue_id])
    duplicate_issue: Mapped["ExtractedIssue"] = relationship(foreign_keys=[duplicate_issue_id])
    reviewer: Mapped[Optional["User"]] = relationship(foreign_keys=[reviewed_by])


class IssueAssignment(Base, UUIDPrimaryKeyMixin):
    """Assignment of an issue to a technician or owner."""

    __tablename__ = "issue_assignments"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_to_name: Mapped[str] = mapped_column(String(150), nullable=False)
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    issue: Mapped["ExtractedIssue"] = relationship(back_populates="assignments")
    assigner: Mapped["User"] = relationship(foreign_keys=[assigned_by])


class IssueAcknowledgement(Base, UUIDPrimaryKeyMixin):
    """Explicit supervisor acknowledgement for Critical and High priority issues."""

    __tablename__ = "issue_acknowledgements"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    handover_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("handovers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default=AcknowledgementStatus.PENDING.value, nullable=False, index=True
    )
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    issue: Mapped["ExtractedIssue"] = relationship(back_populates="acknowledgements")
    handover: Mapped["Handover"] = relationship(foreign_keys=[handover_id])
    supervisor: Mapped[Optional["User"]] = relationship(foreign_keys=[supervisor_id])


class IssueComment(Base, UUIDPrimaryKeyMixin):
    """Progress updates and comments on an issue."""

    __tablename__ = "issue_comments"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    issue: Mapped["ExtractedIssue"] = relationship(back_populates="comments")
    author: Mapped["User"] = relationship(foreign_keys=[user_id])


class IssueStatusHistory(Base, UUIDPrimaryKeyMixin):
    """Chronological record of issue status transitions."""

    __tablename__ = "issue_status_history"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("extracted_issues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    old_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    issue: Mapped["ExtractedIssue"] = relationship(back_populates="status_history")
    changer: Mapped["User"] = relationship(foreign_keys=[changed_by])
