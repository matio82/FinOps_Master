"""Financial Case & SettlementAllocation models - Core of the Financial Event Engine."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import CaseOriginType, CaseStatus
from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class FinancialCase(Base):
    __tablename__ = "financial_cases"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    case_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    origin_type: Mapped[str] = mapped_column(
        String(30), default=CaseOriginType.BANK_TRANSACTION.value, nullable=False
    )  # bank_transaction / employee_expense / manual
    bank_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("bank_transactions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(30), default=CaseStatus.NEW.value, nullable=False, index=True
    )
    direction: Mapped[str | None] = mapped_column(String(10), nullable=True)  # inbound / outbound

    # Confidence & AI
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Primary matching targets (while SettlementAllocation handles 1-N / N-1 splits)
    matched_party_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("parties.id", ondelete="SET NULL"), nullable=True
    )
    matched_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True
    )
    matched_contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True
    )

    # Organizational allocation (Branches, Cost Centers, Projects)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("cost_centers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    expense_category: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Human workflow & submitter
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    human_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Financial details (canonical IRR)
    amount: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="IRR", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata
    tags: Mapped[list | dict | None] = mapped_column(JSONType, nullable=True)
    confidence_details: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    extra_data: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    bank_transaction = relationship("BankTransaction", back_populates="financial_cases")
    evidence_items = relationship("Evidence", back_populates="financial_case", cascade="all, delete-orphan")
    match_results = relationship("MatchResult", back_populates="financial_case", cascade="all, delete-orphan")
    settlement_allocations = relationship(
        "SettlementAllocation", back_populates="financial_case", cascade="all, delete-orphan"
    )
    accounting_entries = relationship("AccountingEntry", back_populates="financial_case", cascade="all, delete-orphan")
    exceptions = relationship("FinancialException", back_populates="financial_case", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="financial_case", cascade="all, delete-orphan")

    @property
    def status_enum(self) -> CaseStatus:
        return CaseStatus(self.status)


class SettlementAllocation(Base):
    """Many-to-many settlement allocation between Financial Cases and Invoices (supports partial/batch)."""

    __tablename__ = "settlement_allocations"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    financial_case_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("financial_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    allocated_amount: Mapped[float] = mapped_column(Numeric(20, 2), nullable=False)
    allocation_type: Mapped[str] = mapped_column(String(20), default="auto", nullable=False)  # auto / manual
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    financial_case = relationship("FinancialCase", back_populates="settlement_allocations")
    invoice = relationship("Invoice", back_populates="allocations")
