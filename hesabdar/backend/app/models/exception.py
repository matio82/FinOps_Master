"""Financial Exception model - Anomalies and human review items."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class FinancialException(Base):
    """Financial exceptions requiring accountant attention.

    Named FinancialException to avoid shadowing Python's built-in Exception.
    """

    __tablename__ = "exceptions"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    financial_case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("financial_cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    exception_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Resolution
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Context
    related_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    related_entity_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    financial_case = relationship("FinancialCase", back_populates="exceptions")


# Backwards-compatible alias if any caller imports Exception from this module
ExceptionModel = FinancialException
