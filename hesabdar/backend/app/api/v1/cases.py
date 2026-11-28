"""Financial Case API endpoints with RBAC, tenant isolation, Graph, and Audit Trail."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import CaseStatus, InvalidTransitionError, UserRole
from app.core.security import mask_sensitive_number
from app.database import get_db
from app.graph.service import FinancialGraphService
from app.models.user import User
from app.schemas.financial_case import (
    CaseCreate,
    CaseDetailResponse,
    CaseList,
    CaseReopenRequest,
    CaseResponse,
    CaseStateTransition,
    CaseUpdate,
    SettlementAllocationCreate,
)
from app.services.accounting_service import AccountingService
from app.services.case_service import CaseService

router = APIRouter()


def _serialize_case_detail(case, graph: dict) -> dict:
    return {
        "id": case.id,
        "company_id": case.company_id,
        "case_number": case.case_number,
        "origin_type": case.origin_type,
        "bank_transaction_id": case.bank_transaction_id,
        "status": case.status,
        "direction": case.direction,
        "confidence_score": case.confidence_score,
        "ai_interpretation": case.ai_interpretation,
        "amount": float(case.amount) if case.amount is not None else None,
        "currency": case.currency,
        "description": case.description,
        "matched_party_id": case.matched_party_id,
        "matched_invoice_id": case.matched_invoice_id,
        "matched_contract_id": case.matched_contract_id,
        "branch_id": case.branch_id,
        "cost_center_id": case.cost_center_id,
        "project_id": case.project_id,
        "expense_category": case.expense_category,
        "assigned_to": case.assigned_to,
        "approved_by": case.approved_by,
        "human_notes": case.human_notes,
        "confidence_details": case.confidence_details,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
        "settled_at": case.settled_at,
        "bank_transaction": (
            {
                "id": str(case.bank_transaction.id),
                "amount": float(case.bank_transaction.amount),
                "transaction_type": case.bank_transaction.transaction_type,
                "reference_number": case.bank_transaction.reference_number,
                "counterparty_name": case.bank_transaction.counterparty_name,
                "counterparty_account": mask_sensitive_number(case.bank_transaction.counterparty_account),
                "transaction_date": case.bank_transaction.transaction_date.isoformat(),
                "description": case.bank_transaction.description,
            }
            if case.bank_transaction
            else None
        ),
        "evidence_items": [
            {
                "id": str(e.id),
                "evidence_type": e.evidence_type,
                "source": e.source,
                "title": e.title,
                "description": e.description,
                "ocr_text": e.ocr_text,
                "extracted_data": e.extracted_data,
                "extraction_confidence": e.extraction_confidence,
                "sender_name": e.sender_name,
                "status": e.status,
                "created_at": e.created_at.isoformat(),
            }
            for e in case.evidence_items
        ],
        "match_results": [
            {
                "id": str(m.id),
                "match_type": m.match_type,
                "target_entity_type": m.target_entity_type,
                "target_entity_id": m.target_entity_id,
                "confidence_score": m.confidence_score,
                "is_confirmed": m.is_confirmed,
                "created_at": m.created_at.isoformat(),
            }
            for m in case.match_results
        ],
        "settlement_allocations": [
            {
                "id": str(s.id),
                "invoice_id": str(s.invoice_id),
                "allocated_amount": float(s.allocated_amount),
                "allocation_type": s.allocation_type,
                "notes": s.notes,
                "created_at": s.created_at.isoformat(),
            }
            for s in case.settlement_allocations
        ],
        "accounting_entries": [
            {
                "id": str(a.id),
                "entry_number": a.entry_number,
                "entry_type": a.entry_type,
                "debit_account": a.debit_account,
                "credit_account": a.credit_account,
                "amount": float(a.amount),
                "is_posted": a.is_posted,
                "posted_to_erp": a.posted_to_erp,
                "description": a.description,
            }
            for a in case.accounting_entries
        ],
        "exceptions": [
            {
                "id": str(ex.id),
                "exception_type": ex.exception_type,
                "severity": ex.severity,
                "description": ex.description,
                "status": ex.status,
                "created_at": ex.created_at.isoformat(),
            }
            for ex in case.exceptions
        ],
        "audit_logs": [
            {
                "id": str(al.id),
                "action": al.action,
                "actor_type": al.actor_type,
                "confidence_score": al.confidence_score,
                "matching_rules": al.matching_rules,
                "reasoning": al.reasoning,
                "old_value": al.old_value,
                "new_value": al.new_value,
                "created_at": al.created_at.isoformat(),
            }
            for al in sorted(case.audit_logs, key=lambda x: x.created_at)
        ],
        "evidence_graph": graph,
    }


@router.post("", response_model=CaseResponse, status_code=201)
async def create_case(
    data: CaseCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.EMPLOYEE)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    service = CaseService(db)
    return await service.create_case(
        company_id=cid,
        origin_type=data.origin_type,
        bank_transaction_id=data.bank_transaction_id,
        amount=data.amount,
        currency=data.currency,
        direction=data.direction,
        description=data.description,
        branch_id=data.branch_id,
        cost_center_id=data.cost_center_id,
        project_id=data.project_id,
        expense_category=data.expense_category,
        submitted_by=current_user.id,
    )


@router.get("", response_model=CaseList)
async def list_cases(
    company_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    direction: Optional[str] = None,
    origin_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = CaseService(db)
    items, total = await service.list_cases(
        company_id=cid,
        status=status,
        direction=direction,
        origin_type=origin_type,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "items": items}


@router.get("/{case_id}", response_model=CaseDetailResponse)
async def get_case_detail(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    graph = await FinancialGraphService(db).build_case_graph(case)
    return _serialize_case_detail(case, graph)


@router.get("/{case_id}/graph")
async def get_case_graph(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    return await FinancialGraphService(db).build_case_graph(case)


@router.patch("/{case_id}", response_model=CaseResponse)
async def update_case(
    case_id: uuid.UUID,
    data: CaseUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        if k != "status":
            setattr(case, k, v)
    await db.flush()
    if data.status:
        try:
            case = await service.transition(case.id, data.status, user_id=current_user.id, notes=data.human_notes)
        except InvalidTransitionError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return case


@router.post("/{case_id}/transition", response_model=CaseResponse)
async def transition_case(
    case_id: uuid.UUID,
    data: CaseStateTransition,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    try:
        case = await service.transition(
            case_id,
            data.target_status,
            user_id=data.user_id or current_user.id,
            notes=data.notes,
        )
        if data.target_status == CaseStatus.CONFIRMED.value and data.create_accounting_entry:
            await AccountingService(db).generate_entry_for_case(case, auto_post=False, user_id=current_user.id)
        return case
    except InvalidTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{case_id}/reopen", response_model=CaseResponse)
async def reopen_case(
    case_id: uuid.UUID,
    data: CaseReopenRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    """Reopen a settled or rejected case with mandatory audit reason."""
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    try:
        return await service.reopen_case(case_id=case_id, reason=data.reason, user_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{case_id}/allocations")
async def allocate_settlement(
    case_id: uuid.UUID,
    data: SettlementAllocationCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    service = CaseService(db)
    case = await service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Financial case not found")
    resolve_company_scope(current_user, case.company_id)
    try:
        alloc = await service.allocate_settlement(
            case_id=case_id,
            invoice_id=data.invoice_id,
            allocated_amount=data.allocated_amount,
            allocation_type="manual",
            user_id=current_user.id,
            notes=data.notes,
        )
        return {
            "id": str(alloc.id),
            "financial_case_id": str(alloc.financial_case_id),
            "invoice_id": str(alloc.invoice_id),
            "allocated_amount": float(alloc.allocated_amount),
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
