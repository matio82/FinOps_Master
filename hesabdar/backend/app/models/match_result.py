"""Match Result model - Records of transaction-evidence-document matching."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class MatchResult(Base):
    __tablename__ = "match_results"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    financial_case_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("financial_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True
    )
    match_type: Mapped[str] = mapped_column(String(30), nullable=False)  # exact/fuzzy/partial/manual
    target_entity_type: Mapped[str | None] = mapped_column(String(30), nullable=True)  # party/invoice/contract/transaction
    target_entity_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    match_details: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    financial_case = relationship("FinancialCase", back_populates="match_results")
    evidence = relationship("Evidence", back_populates="match_results")
