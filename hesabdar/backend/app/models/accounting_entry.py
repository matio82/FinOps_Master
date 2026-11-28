"""Accounting Entry and Idempotent ERP SyncJob models."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class AccountingEntry(Base):
    __tablename__ = "accounting_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    financial_case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("financial_cases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    entry_number: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False)
    debit_account: Mapped[str] = mapped_column(String(100), nullable=False)
    credit_account: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(20, 2), nullable=False)
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("cost_centers.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    is_posted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    posted_to_erp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    erp_system: Mapped[str | None] = mapped_column(String(30), nullable=True)
    erp_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    raw_data: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    financial_case = relationship("FinancialCase", back_populates="accounting_entries")
    sync_jobs = relationship("SyncJob", back_populates="accounting_entry", cascade="all, delete-orphan")


class SyncJob(Base):
    """Idempotent sync execution tracking for external accounting software (Sepidar/Holoo/Excel)."""

    __tablename__ = "sync_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    accounting_entry_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("accounting_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    erp_system: Mapped[str] = mapped_column(String(30), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="previewed", nullable=False)  # previewed/succeeded/failed
    payload_preview: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    accounting_entry = relationship("AccountingEntry", back_populates="sync_jobs")
