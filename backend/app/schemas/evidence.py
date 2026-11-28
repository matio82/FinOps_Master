"""Pydantic schemas for Evidence & Finance Account Submissions."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class EvidenceCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    financial_case_id: Optional[uuid.UUID] = None
    finance_account_id: Optional[uuid.UUID] = None
    evidence_type: str
    source: str
    source_ref: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    sender_name: Optional[str] = None
    sender_phone: Optional[str] = None
    create_expense_case: bool = False
    branch_name: Optional[str] = None
    cost_center_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None


class EvidenceCorrection(BaseModel):
    """Allows accountant manual correction of OCR/extracted fields while preserving raw ocr_text."""

    extracted_data: Optional[dict[str, Any]] = None
    normalized_amount_irr: Optional[float] = None
    detected_currency: Optional[str] = None
    is_verified: Optional[bool] = None
    correction_note: Optional[str] = None


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    financial_case_id: Optional[uuid.UUID] = None
    finance_account_id: Optional[uuid.UUID] = None
    evidence_type: str
    source: str
    source_ref: Optional[str] = None
    is_authorized_source: bool
    title: Optional[str] = None
    description: Optional[str] = None
    original_filename: Optional[str] = None
    file_hash: Optional[str] = None
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    ocr_text: Optional[str] = None
    transcript_text: Optional[str] = None
    extracted_data: Optional[dict[str, Any]] = None
    extraction_confidence: Optional[float] = None
    ai_model: Optional[str] = None
    detected_currency: Optional[str] = None
    normalized_amount_irr: Optional[float] = None
    sender_name: Optional[str] = None
    sender_phone: Optional[str] = None
    status: str
    is_verified: bool
    created_at: datetime


class EvidenceList(BaseModel):
    total: int
    items: list[EvidenceResponse]
