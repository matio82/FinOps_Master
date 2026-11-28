"""Pydantic schemas for Financial Cases and Settlement Allocations."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class CaseCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    origin_type: str = "manual"
    bank_transaction_id: Optional[uuid.UUID] = None
    direction: Optional[str] = None
    amount: Optional[float] = None
    currency: str = "IRR"
    description: Optional[str] = None
    branch_id: Optional[uuid.UUID] = None
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    expense_category: Optional[str] = None


class CaseUpdate(BaseModel):
    status: Optional[str] = None
    human_notes: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    matched_party_id: Optional[uuid.UUID] = None
    matched_invoice_id: Optional[uuid.UUID] = None
    matched_contract_id: Optional[uuid.UUID] = None
    branch_id: Optional[uuid.UUID] = None
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    expense_category: Optional[str] = None


class CaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    case_number: int
    origin_type: str
    bank_transaction_id: Optional[uuid.UUID] = None
    status: str
    direction: Optional[str] = None
    confidence_score: Optional[float] = None
    ai_interpretation: Optional[str] = None
    amount: Optional[float] = None
    currency: str
    description: Optional[str] = None
    matched_party_id: Optional[uuid.UUID] = None
    matched_invoice_id: Optional[uuid.UUID] = None
    matched_contract_id: Optional[uuid.UUID] = None
    branch_id: Optional[uuid.UUID] = None
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    expense_category: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    approved_by: Optional[uuid.UUID] = None
    human_notes: Optional[str] = None
    confidence_details: Optional[dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
    settled_at: Optional[datetime] = None


class CaseDetailResponse(CaseResponse):
    bank_transaction: Optional[dict[str, Any]] = None
    evidence_items: list[dict[str, Any]] = []
    match_results: list[dict[str, Any]] = []
    settlement_allocations: list[dict[str, Any]] = []
    accounting_entries: list[dict[str, Any]] = []
    exceptions: list[dict[str, Any]] = []
    audit_logs: list[dict[str, Any]] = []
    evidence_graph: Optional[dict[str, Any]] = None


class CaseList(BaseModel):
    total: int
    items: list[CaseResponse]


class CaseStateTransition(BaseModel):
    target_status: str
    user_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None
    create_accounting_entry: bool = True


class SettlementAllocationCreate(BaseModel):
    invoice_id: uuid.UUID
    allocated_amount: float
    notes: Optional[str] = None


class CaseReopenRequest(BaseModel):
    reason: str
