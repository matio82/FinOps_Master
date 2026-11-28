"""Invoices API endpoints (Sales AR & Purchase AP) with RBAC & tenant scoping."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import UserRole
from app.database import get_db
from app.models.invoice import Invoice
from app.models.user import User
from app.schemas.party import InvoiceCreate, InvoiceList, InvoiceResponse

router = APIRouter()


@router.post("", response_model=InvoiceResponse, status_code=201)
async def create_invoice(
    data: InvoiceCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    status = "pending"
    if data.paid_amount >= data.total_amount and data.total_amount > 0:
        status = "paid"
    elif data.paid_amount > 0:
        status = "partially_paid"

    payload = data.model_dump()
    payload["company_id"] = cid
    inv = Invoice(**payload, status=status)
    db.add(inv)
    await db.flush()
    return inv


@router.get("", response_model=InvoiceList)
async def list_invoices(
    company_id: Optional[uuid.UUID] = None,
    party_id: Optional[uuid.UUID] = None,
    invoice_type: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(Invoice)
    cq = select(func.count(Invoice.id))
    if cid:
        q = q.where(Invoice.company_id == cid)
        cq = cq.where(Invoice.company_id == cid)
    if party_id:
        q = q.where(Invoice.party_id == party_id)
        cq = cq.where(Invoice.party_id == party_id)
    if invoice_type:
        q = q.where(Invoice.invoice_type == invoice_type)
        cq = cq.where(Invoice.invoice_type == invoice_type)
    if status:
        q = q.where(Invoice.status == status)
        cq = cq.where(Invoice.status == status)

    total = (await db.execute(cq)).scalar() or 0
    items = list((await db.execute(q.order_by(Invoice.issue_date.desc()).offset(offset).limit(limit))).scalars().all())
    return {"total": total, "items": items}


@router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    inv = (await db.execute(select(Invoice).where(Invoice.id == invoice_id))).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    resolve_company_scope(current_user, inv.company_id)
    return inv
