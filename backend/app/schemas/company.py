"""Pydantic schemas for multi-tenant companies, branches, cost centers, projects, and finance accounts."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CompanyCreate(BaseModel):
    name: str
    legal_name: Optional[str] = None
    tax_id: Optional[str] = None
    national_id: Optional[str] = None
    default_currency: str = "IRR"
    auto_confirm_threshold: float = 85.0
    review_threshold: float = 60.0
    expense_approval_limit: float = 500_000_000.0


class CompanyResponse(ORMBase):
    id: uuid.UUID
    name: str
    legal_name: Optional[str] = None
    tax_id: Optional[str] = None
    national_id: Optional[str] = None
    default_currency: str
    auto_confirm_threshold: float
    review_threshold: float
    expense_approval_limit: float
    is_active: bool
    created_at: datetime


class BranchCreate(BaseModel):
    company_id: uuid.UUID
    name: str
    code: Optional[str] = None
    address: Optional[str] = None


class BranchResponse(ORMBase):
    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    code: Optional[str] = None
    address: Optional[str] = None
    is_active: bool
    created_at: datetime


class CostCenterCreate(BaseModel):
    company_id: uuid.UUID
    branch_id: Optional[uuid.UUID] = None
    code: Optional[str] = None
    name: str
    budget_limit: Optional[float] = None


class CostCenterResponse(ORMBase):
    id: uuid.UUID
    company_id: uuid.UUID
    branch_id: Optional[uuid.UUID] = None
    code: Optional[str] = None
    name: str
    budget_limit: Optional[float] = None
    is_active: bool
    created_at: datetime


class ProjectCreate(BaseModel):
    company_id: uuid.UUID
    cost_center_id: Optional[uuid.UUID] = None
    code: Optional[str] = None
    name: str
    budget: Optional[float] = None


class ProjectResponse(ORMBase):
    id: uuid.UUID
    company_id: uuid.UUID
    cost_center_id: Optional[uuid.UUID] = None
    code: Optional[str] = None
    name: str
    budget: Optional[float] = None
    status: str
    created_at: datetime


class FinanceAccountCreate(BaseModel):
    company_id: uuid.UUID
    channel_type: str
    account_identifier: str
    display_name: Optional[str] = None
    is_authorized: bool = True
    allowed_senders: Optional[list[Any]] = None
    config_json: Optional[dict[str, Any]] = None


class FinanceAccountResponse(ORMBase):
    id: uuid.UUID
    company_id: uuid.UUID
    channel_type: str
    account_identifier: str
    display_name: Optional[str] = None
    is_authorized: bool
    allowed_senders: Optional[list[Any]] = None
    is_active: bool
    created_at: datetime
