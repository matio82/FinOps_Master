"""Dashboard, Profit & Loss, Party Balances, and Natural-Language Q&A endpoints."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, resolve_company_scope
from app.database import get_db
from app.models.user import User
from app.schemas.dashboard import DashboardAskRequest, DashboardAskResponse, DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get("", response_model=DashboardResponse)
async def get_dashboard(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    return await DashboardService(db).get_dashboard(company_id=cid)


@router.get("/balances")
async def get_party_balances(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    return await DashboardService(db).get_party_balances(company_id=cid)


@router.get("/pnl")
async def get_profit_and_loss(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    return await DashboardService(db).get_profit_and_loss(company_id=cid)


@router.post("/ask", response_model=DashboardAskResponse)
async def ask_financial_question(
    req: DashboardAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, req.company_id)
    return await DashboardService(db).ask_question(req.question, company_id=cid)
