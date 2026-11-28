"""Evidence API endpoints with RBAC & tenant isolation."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import UserRole
from app.database import get_db
from app.models.user import User
from app.schemas.evidence import EvidenceCorrection, EvidenceCreate, EvidenceList, EvidenceResponse
from app.services.evidence_service import EvidenceService

router = APIRouter()


@router.post("", response_model=EvidenceResponse, status_code=201)
async def create_evidence(
    data: EvidenceCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.EMPLOYEE)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    service = EvidenceService(db)
    return await service.create_evidence(
        company_id=cid,
        financial_case_id=data.financial_case_id,
        finance_account_id=data.finance_account_id,
        evidence_type=data.evidence_type,
        source=data.source,
        source_ref=data.source_ref,
        title=data.title,
        description=data.description,
        sender_name=data.sender_name or current_user.name,
        sender_phone=data.sender_phone or current_user.phone,
        submitted_by=current_user.id,
        create_expense_case=data.create_expense_case,
        branch_name=data.branch_name,
        cost_center_id=data.cost_center_id,
        project_id=data.project_id,
    )


@router.post("/upload", response_model=EvidenceResponse, status_code=201)
async def upload_evidence_file(
    evidence_type: str = Form("receipt"),
    source: str = Form("upload"),
    company_id: Optional[uuid.UUID] = Form(None),
    financial_case_id: Optional[uuid.UUID] = Form(None),
    finance_account_id: Optional[uuid.UUID] = Form(None),
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    sender_name: Optional[str] = Form(None),
    sender_phone: Optional[str] = Form(None),
    create_expense_case: bool = Form(True),
    branch_name: Optional[str] = Form(None),
    cost_center_id: Optional[uuid.UUID] = Form(None),
    project_id: Optional[uuid.UUID] = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.EMPLOYEE)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = EvidenceService(db)
    try:
        return await service.save_upload(
            file=file,
            evidence_type=evidence_type,
            source=source,
            company_id=cid,
            financial_case_id=financial_case_id,
            finance_account_id=finance_account_id,
            title=title,
            description=description,
            sender_name=sender_name or current_user.name,
            sender_phone=sender_phone or current_user.phone,
            submitted_by=current_user.id,
            create_expense_case=create_expense_case,
            branch_name=branch_name,
            cost_center_id=cost_center_id,
            project_id=project_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=EvidenceList)
async def list_evidence(
    company_id: Optional[uuid.UUID] = None,
    financial_case_id: Optional[uuid.UUID] = None,
    evidence_type: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = EvidenceService(db)
    items, total = await service.list_evidence(
        company_id=cid,
        financial_case_id=financial_case_id,
        evidence_type=evidence_type,
        source=source,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "items": items}


@router.get("/{evidence_id}", response_model=EvidenceResponse)
async def get_evidence(
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = EvidenceService(db)
    ev = await service.get_evidence(evidence_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found")
    resolve_company_scope(current_user, ev.company_id)
    return ev


@router.post("/{evidence_id}/attach/{case_id}", response_model=EvidenceResponse)
async def attach_evidence(
    evidence_id: uuid.UUID,
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    service = EvidenceService(db)
    ev = await service.get_evidence(evidence_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found")
    resolve_company_scope(current_user, ev.company_id)
    return await service.attach_to_case(evidence_id, case_id)


@router.patch("/{evidence_id}", response_model=EvidenceResponse)
async def correct_evidence(
    evidence_id: uuid.UUID,
    data: EvidenceCorrection,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    """Correct extracted OCR/AI fields while preserving raw ocr_text and logging audit trail."""
    service = EvidenceService(db)
    ev = await service.get_evidence(evidence_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found")
    resolve_company_scope(current_user, ev.company_id)
    return await service.correct_evidence(
        evidence_id=evidence_id,
        updates=data.model_dump(exclude_unset=True),
        user_id=current_user.id,
    )
