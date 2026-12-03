import uuid
from datetime import date, datetime, time

from sqlalchemy import Date, DateTime, ForeignKey, String, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDPrimaryKeyMixin, utcnow


class Factory(Base, UUIDPrimaryKeyMixin):
    """Manufacturing plant / factory site."""

    __tablename__ = "factories"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    users: Mapped[list["User"]] = relationship(back_populates="factory")
    production_lines: Mapped[list["ProductionLine"]] = relationship(
        back_populates="factory", cascade="all, delete-orphan"
    )
    shifts: Mapped[list["Shift"]] = relationship(
        back_populates="factory", cascade="all, delete-orphan"
    )


class ProductionLine(Base, UUIDPrimaryKeyMixin):
    """Production line within a factory."""

    __tablename__ = "production_lines"
    __table_args__ = (UniqueConstraint("factory_id", "code", name="uq_line_factory_code"),)

    factory_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("factories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    factory: Mapped["Factory"] = relationship(back_populates="production_lines")
    machines: Mapped[list["Machine"]] = relationship(
        back_populates="production_line", cascade="all, delete-orphan"
    )


class Machine(Base, UUIDPrimaryKeyMixin):
    """Industrial machine or equipment asset."""

    __tablename__ = "machines"

    production_line_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("production_lines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    machine_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Operational", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    production_line: Mapped["ProductionLine"] = relationship(back_populates="machines")


class Shift(Base, UUIDPrimaryKeyMixin):
    """Production shift instance (e.g., Morning, Afternoon, Night on a specific date)."""

    __tablename__ = "shifts"
    __table_args__ = (
        UniqueConstraint("factory_id", "name", "shift_date", name="uq_shift_factory_name_date"),
    )

    factory_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("factories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    factory: Mapped["Factory"] = relationship(back_populates="shifts")
    handovers: Mapped[list["Handover"]] = relationship(back_populates="shift")
