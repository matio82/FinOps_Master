"""Pydantic schemas for Bank Accounts & Transactions."""

import uuid
from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class BankAccountCreate(BaseModel):
    company_id: Optional[uuid.UUID] = None
    party_id: Optional[uuid.UUID] = None
    bank_name: str
    bank_code: Optional[str] = None
    account_number: str
    account_name: Optional[str] = None
    card_number: Optional[str] = None
    iban: Optional[str] = None
    current_balance: Optional[float] = 0.0
    currency: str = "IRR"
    is_company_account: bool = True
    api_config: Optional[dict[str, Any]] = None


class BankAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    bank_name: str
    account_number: str
    account_name: Optional[str] = None
    card_number: Optional[str] = None
    iban: Optional[str] = None
    current_balance: Optional[float] = None
    currency: str
    is_active: bool
    is_company_account: bool
    created_at: datetime


class TransactionBase(BaseModel):
    company_id: Optional[uuid.UUID] = None
    bank_account_id: uuid.UUID
    amount: float
    transaction_type: str = Field(..., pattern="^(credit|debit)$")
    description: Optional[str] = None
    reference_number: Optional[str] = None
    counterparty_account: Optional[str] = None
    counterparty_name: Optional[str] = None
    counterparty_bank: Optional[str] = None
    transaction_date: date
    transaction_time: Optional[str] = None
    currency: str = "IRR"
    balance_after: Optional[float] = None
    channel: Optional[str] = None
    raw_data: Optional[dict[str, Any]] = None


class TransactionCreate(TransactionBase):
    auto_match: bool = True


class TransactionResponse(TransactionBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


class TransactionList(BaseModel):
    total: int
    items: list[TransactionResponse]
