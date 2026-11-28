"""Parties & Contracts endpoints with RBAC & tenant isolation."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import UserRole
from app.core.normalization import normalize_persian_name
from app.database import get_db
from app.models.contract import Contract
from app.models.party import Party
from app.models.user import User
from app.schemas.party import (
    ContractCreate,
    ContractList,
    ContractResponse,
    PartyCreate,
    PartyList,
    PartyResponse,
)

router = APIRouter()


@router.post("", response_model=PartyResponse, status_code=201)
async def create_party(
    data: PartyCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    payload["normalized_name"] = normalize_persian_name(data.name)
    party = Party(**payload)
    db.add(party)
    await db.flush()
    return party


@router.get("", response_model=PartyList)
async def list_parties(
    company_id: Optional[uuid.UUID] = None,
    party_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(Party)
    cq = select(func.count(Party.id))
    if cid:
        q = q.where(Party.company_id == cid)
        cq = cq.where(Party.company_id == cid)
    if party_type:
        q = q.where(Party.type == party_type)
        cq = cq.where(Party.type == party_type)

    total = (await db.execute(cq)).scalar() or 0
    items = list((await db.execute(q.order_by(Party.created_at.desc()).offset(offset).limit(limit))).scalars().all())
    return {"total": total, "items": items}


@router.post("/contracts", response_model=ContractResponse, status_code=201)
async def create_contract(
    data: ContractCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    contract = Contract(**payload)
    db.add(contract)
    await db.flush()
    return contract


@router.get("/contracts", response_model=ContractList)
async def list_contracts(
    company_id: Optional[uuid.UUID] = None,
    party_id: Optional[uuid.UUID] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(Contract)
    cq = select(func.count(Contract.id))
    if cid:
        q = q.where(Contract.company_id == cid)
        cq = cq.where(Contract.company_id == cid)
    if party_id:
        q = q.where(Contract.party_id == party_id)
        cq = cq.where(Contract.party_id == party_id)

    total = (await db.execute(cq)).scalar() or 0
    items = list((await db.execute(q.order_by(Contract.created_at.desc()).offset(offset).limit(limit))).scalars().all())
    return {"total": total, "items": items}


@router.get("/{party_id}", response_model=PartyResponse)
async def get_party(
    party_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    party = (await db.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not party:
        raise HTTPException(status_code=404, detail="Party not found")
    resolve_company_scope(current_user, party.company_id)
    return party
