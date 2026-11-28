"""Pydantic schemas for Parties, Invoices, and Contracts."""

import uuid
from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class PartyCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    name: str
    type: str = "other"
    phone: Optional[str] = None
    email: Optional[str] = None
    tax_id: Optional[str] = None
    national_id: Optional[str] = None
    bank_account_number: Optional[str] = None
    iban: Optional[str] = None
    card_number: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None
    is_verified_vendor: bool = False


class PartyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    name: str
    type: str
    phone: Optional[str] = None
    email: Optional[str] = None
    tax_id: Optional[str] = None
    national_id: Optional[str] = None
    bank_account_number: Optional[str] = None
    iban: Optional[str] = None
    card_number: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None
    is_verified_vendor: bool
    created_at: datetime


class PartyList(BaseModel):
    total: int
    items: list[PartyResponse]


class InvoiceCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    invoice_number: str
    invoice_type: str = "sales"  # sales / purchase
    party_id: Optional[uuid.UUID] = None
    contract_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    cost_center_id: Optional[uuid.UUID] = None
    issue_date: date
    due_date: Optional[date] = None
    total_amount: float
    paid_amount: float = 0.0
    tax_amount: Optional[float] = None
    discount_amount: Optional[float] = None
    currency: str = "IRR"
    description: Optional[str] = None
    items: Optional[list[Any] | dict[str, Any]] = None


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    invoice_number: str
    invoice_type: str
    party_id: Optional[uuid.UUID] = None
    contract_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    cost_center_id: Optional[uuid.UUID] = None
    issue_date: date
    due_date: Optional[date] = None
    total_amount: float
    paid_amount: float
    remaining_amount: float
    is_fully_paid: bool
    currency: str
    status: str
    description: Optional[str] = None
    created_at: datetime


class InvoiceList(BaseModel):
    total: int
    items: list[InvoiceResponse]


class ContractCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    contract_number: str
    party_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    title: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    total_value: Optional[float] = None
    description: Optional[str] = None


class ContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    contract_number: str
    party_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    title: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    total_value: Optional[float] = None
    status: str
    description: Optional[str] = None
    created_at: datetime


class ContractList(BaseModel):
    total: int
    items: list[ContractResponse]
