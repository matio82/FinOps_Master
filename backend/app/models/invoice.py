"""Invoice model - Supports both Sales (AR) and Purchase (AP) invoices."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import InvoiceType
from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    invoice_type: Mapped[str] = mapped_column(
        String(20), default=InvoiceType.SALES.value, nullable=False, index=True
    )  # sales (AR) / purchase (AP)
    party_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("parties.id", ondelete="SET NULL"), nullable=True, index=True
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("cost_centers.id", ondelete="SET NULL"), nullable=True
    )
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    total_amount: Mapped[float] = mapped_column(Numeric(20, 2), nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(20, 2), default=0, nullable=False)
    tax_amount: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    discount_amount: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="IRR", nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )  # pending/partially_paid/paid/overdue/cancelled
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    items: Mapped[list | dict | None] = mapped_column(JSONType, nullable=True)
    raw_data: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    allocations = relationship("SettlementAllocation", back_populates="invoice", cascade="all, delete-orphan")

    @property
    def remaining_amount(self) -> float:
        return max(float(self.total_amount) - float(self.paid_amount), 0.0)

    @property
    def is_fully_paid(self) -> bool:
        return float(self.paid_amount) >= float(self.total_amount)
