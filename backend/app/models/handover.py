import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import HandoverStatus, ProcessingStatus


class Handover(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Shift handover record created by an outgoing supervisor and reviewed by incoming."""

    __tablename__ = "handovers"

    shift_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    outgoing_supervisor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    incoming_supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default=HandoverStatus.DRAFT.value, nullable=False, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    shift: Mapped["Shift"] = relationship(back_populates="handovers")
    outgoing_supervisor: Mapped["User"] = relationship(foreign_keys=[outgoing_supervisor_id])
    incoming_supervisor: Mapped[Optional["User"]] = relationship(
        foreign_keys=[incoming_supervisor_id]
    )
    uploaded_files: Mapped[list["UploadedFile"]] = relationship(
        back_populates="handover", cascade="all, delete-orphan"
    )


class UploadedFile(Base, UUIDPrimaryKeyMixin):
    """Multimodal input file or operational text note uploaded to a handover."""

    __tablename__ = "uploaded_files"

    handover_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    file_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(32), default=ProcessingStatus.PENDING.value, nullable=False, index=True
    )
    raw_extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    handover: Mapped["Handover"] = relationship(back_populates="uploaded_files")
    uploader: Mapped["User"] = relationship(foreign_keys=[uploaded_by])
    issue_sources: Mapped[list["IssueSource"]] = relationship(back_populates="uploaded_file")
