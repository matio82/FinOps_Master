"""Transaction API endpoints with RBAC, column-mapped CSV import, and sensitive number masking."""

import json
import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.connectors.bank import BankStatementCSVImporter
from app.core.enums import UserRole
from app.core.security import mask_sensitive_number
from app.database import get_db
from app.models.user import User
from app.schemas.transaction import TransactionCreate, TransactionList, TransactionResponse
from app.services.transaction_service import TransactionService

router = APIRouter()


def _masked_tx(tx) -> TransactionResponse:
    resp = TransactionResponse.model_validate(tx)
    resp.counterparty_account = mask_sensitive_number(resp.counterparty_account)
    return resp


@router.post("", response_model=TransactionResponse, status_code=201)
async def ingest_transaction(
    data: TransactionCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    service = TransactionService(db)
    try:
        transaction, _case = await service.ingest_transaction(payload)
        return _masked_tx(transaction)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/import-csv")
async def import_bank_csv(
    bank_account_id: uuid.UUID = Form(...),
    company_id: Optional[uuid.UUID] = Form(None),
    auto_match: bool = Form(True),
    column_mapping: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    """Import bank transactions from CSV with optional custom JSON column mapping."""
    cid = resolve_company_scope(current_user, company_id)
    parsed_map = None
    if column_mapping:
        try:
            parsed_map = json.loads(column_mapping)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column_mapping JSON: {exc}")

    content = await file.read()
    rows = BankStatementCSVImporter.parse_csv_bytes(
        content,
        bank_account_id=bank_account_id,
        company_id=cid,
        auto_match=auto_match,
        column_mapping=parsed_map,
    )
    service = TransactionService(db)
    imported = []
    for row in rows:
        tx, case = await service.ingest_transaction(row)
        imported.append({"transaction_id": str(tx.id), "case_id": str(case.id) if case else None})
    return {"imported_count": len(imported), "items": imported}


@router.get("", response_model=TransactionList)
async def list_transactions(
    company_id: Optional[uuid.UUID] = None,
    transaction_type: Optional[str] = Query(None, pattern="^(credit|debit)$"),
    bank_account_id: Optional[uuid.UUID] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = TransactionService(db)
    items, total = await service.list_transactions(
        company_id=cid,
        transaction_type=transaction_type,
        bank_account_id=bank_account_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "items": [_masked_tx(t) for t in items]}


@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = TransactionService(db)
    transaction = await service.get_transaction(transaction_id)
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    resolve_company_scope(current_user, transaction.company_id)
    return _masked_tx(transaction)
