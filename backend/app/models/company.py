"""Multi-tenant organization models: Company, Branch, CostCenter, Project, FinanceAccount."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import JSONType, UUIDType, new_uuid, utcnow


class Company(Base):
    """Tenant representing a company using the Financial Operating Layer."""

    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    legal_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    national_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    default_currency: Mapped[str] = mapped_column(String(10), default="IRR", nullable=False)

    # Financial control policies
    auto_confirm_threshold: Mapped[float] = mapped_column(Float, default=85.0, nullable=False)
    review_threshold: Mapped[float] = mapped_column(Float, default=60.0, nullable=False)
    expense_approval_limit: Mapped[float] = mapped_column(
        Numeric(20, 2), default=500_000_000.0, nullable=False
    )  # 500M IRR default ceiling before over_limit exception
    unusual_expense_multiplier: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    settings_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    # Relationships
    branches = relationship("Branch", back_populates="company", cascade="all, delete-orphan")
    cost_centers = relationship("CostCenter", back_populates="company", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="company", cascade="all, delete-orphan")
    finance_accounts = relationship("FinanceAccount", back_populates="company", cascade="all, delete-orphan")


class Branch(Base):
    """Company branch (e.g., شعبه مرکزی, شعبه تهران)."""

    __tablename__ = "branches"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    company = relationship("Company", back_populates="branches")


class CostCenter(Base):
    """Cost center for expense allocation and management reporting."""

    __tablename__ = "cost_centers"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    budget_limit: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    company = relationship("Company", back_populates="cost_centers")


class Project(Base):
    """Company project linked to contracts, invoices, and expenses."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("cost_centers.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    budget: Mapped[float | None] = mapped_column(Numeric(20, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    company = relationship("Company", back_populates="projects")


class FinanceAccount(Base):
    """Authorized company channel/number where employees & systems submit financial evidence."""

    __tablename__ = "finance_accounts"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_type: Mapped[str] = mapped_column(String(30), nullable=False)  # telegram/whatsapp/email/sms/upload
    account_identifier: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_authorized: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allowed_senders: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    config_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    company = relationship("Company", back_populates="finance_accounts")


class NumberCounter(Base):
    """Atomic sequence table for collision-free case_number and entry_number generation."""

    __tablename__ = "number_counters"

    scope: Mapped[str] = mapped_column(String(100), primary_key=True)
    current_value: Mapped[int] = mapped_column(default=0, nullable=False)
