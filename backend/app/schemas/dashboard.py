"""Pydantic schemas for Accounting, Matching, Exceptions, Graph, and Dashboard."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict

# === Accounting ===

class AccountingEntryCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    financial_case_id: Optional[uuid.UUID] = None
    entry_type: str = "journal"
    debit_account: str
    credit_account: str
    amount: float
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    description: Optional[str] = None
    entry_date: datetime
    erp_system: Optional[str] = None


class AccountingEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    financial_case_id: Optional[uuid.UUID] = None
    entry_number: Optional[str] = None
    entry_type: str
    debit_account: str
    credit_account: str
    amount: float
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    description: Optional[str] = None
    entry_date: datetime
    is_posted: bool
    posted_to_erp: bool
    erp_system: Optional[str] = None
    erp_reference: Optional[str] = None
    created_at: datetime


# === Matching ===

class MatchRequest(BaseModel):
    case_id: uuid.UUID
    evidence_id: Optional[uuid.UUID] = None
    invoice_id: Optional[uuid.UUID] = None
    party_id: Optional[uuid.UUID] = None
    force: bool = False


class MatchResponse(BaseModel):
    case_id: uuid.UUID
    status: str
    confidence_score: float
    classification: str
    reasons: list[str] = []
    warnings: list[str] = []
    matched_party_id: Optional[uuid.UUID] = None
    matched_invoice_id: Optional[uuid.UUID] = None
    matched_contract_id: Optional[uuid.UUID] = None
    needs_human_review: bool
    exceptions_created: list[str] = []


# === Exceptions ===

class ExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    financial_case_id: Optional[uuid.UUID] = None
    exception_type: str
    severity: str
    description: Optional[str] = None
    status: str
    priority: int
    resolution_note: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    created_at: datetime


class ExceptionList(BaseModel):
    total: int
    items: list[ExceptionResponse]


class ExceptionResolve(BaseModel):
    resolution_note: Optional[str] = None
    resolved_by: Optional[uuid.UUID] = None
    status: str = "resolved"


# === Dashboard ===

class DashboardSummary(BaseModel):
    total_cases: int
    open_cases: int
    confirmed_cases: int
    needs_review: int
    exceptions: int
    total_inflow: float
    total_outflow: float
    cash_position: float
    accounts_receivable: float
    accounts_payable: float
    unmatched_transactions: int
    outstanding_invoices_count: int = 0
    pending_payments_amount: float = 0.0
    employee_expenses_amount: float = 0.0


class CashFlowPoint(BaseModel):
    date: str
    inflow: float
    outflow: float
    balance: float


class DashboardResponse(BaseModel):
    summary: DashboardSummary
    cash_flow: list[CashFlowPoint]
    recent_cases: list[dict[str, Any]]
    recent_exceptions: list[dict[str, Any]]
    cost_center_breakdown: list[dict[str, Any]] = []


class DashboardAskRequest(BaseModel):
    question: str
    company_id: Optional[uuid.UUID] = None


class DashboardAskResponse(BaseModel):
    question: str
    answer: str
    data_context: dict[str, Any]
