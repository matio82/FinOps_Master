"""Bank Transaction model."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class BankTransaction(Base):
    __tablename__ = "bank_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount: Mapped[float] = mapped_column(Numeric(20, 2), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False)  # credit/debit
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_number: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    counterparty_account: Mapped[str | None] = mapped_column(String(50), nullable=True)
    counterparty_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    counterparty_bank: Mapped[str | None] = mapped_column(String(100), nullable=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    transaction_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="IRR", nullable=False)
    balance_after: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(50), nullable=True)  # open_banking/csv_import/sms/online/pos
    raw_data: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    bank_account = relationship("BankAccount", back_populates="transactions")
    financial_cases = relationship("FinancialCase", back_populates="bank_transaction")
