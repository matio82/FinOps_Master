"""Matching API endpoints with RBAC & tenant scoping."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles, resolve_company_scope
from app.core.enums import CaseStatus, UserRole
from app.database import get_db
from app.models.financial_case import FinancialCase
from app.models.user import User
from app.schemas.dashboard import MatchRequest, MatchResponse
from app.services.evidence_service import EvidenceService
from app.services.matching_service import MatchingEngine

router = APIRouter()


@router.post("/run", response_model=MatchResponse)
async def run_matching(
    req: MatchRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    case = (await db.execute(select(FinancialCase).where(FinancialCase.id == req.case_id))).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)

    if req.evidence_id:
        await EvidenceService(db).attach_to_case(req.evidence_id, case.id)

    engine = MatchingEngine(db)
    return await engine.match_case(
        case,
        force_invoice_id=req.invoice_id,
        force_party_id=req.party_id,
    )


@router.post("/batch")
async def run_batch_matching(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(FinancialCase).where(
        FinancialCase.status.in_([CaseStatus.NEW.value, CaseStatus.EVIDENCE_FOUND.value, CaseStatus.NEEDS_REVIEW.value])
    )
    if cid:
        q = q.where(FinancialCase.company_id == cid)

    cases = (await db.execute(q.limit(50))).scalars().all()
    engine = MatchingEngine(db)
    results = [await engine.match_case(c) for c in cases]
    return {"processed": len(results), "results": results}
