"""Organization, Settings, Users, Audit Logs, Bank & Finance Accounts endpoints."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import UserRole
from app.core.security import encrypt_secret_dict, mask_sensitive_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.bank_account import BankAccount
from app.models.company import Branch, Company, CostCenter, FinanceAccount, Project
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.company import (
    BranchCreate,
    BranchResponse,
    CompanyCreate,
    CompanyResponse,
    CostCenterCreate,
    CostCenterResponse,
    FinanceAccountCreate,
    FinanceAccountResponse,
    ProjectCreate,
    ProjectResponse,
)
from app.schemas.transaction import BankAccountCreate, BankAccountResponse
from app.services.case_service import CaseService

router = APIRouter()


class CompanyPolicyUpdate(BaseModel):
    auto_confirm_threshold: Optional[float] = None
    review_threshold: Optional[float] = None
    expense_approval_limit: Optional[float] = None
    default_currency: Optional[str] = None


@router.post("/companies", response_model=CompanyResponse, status_code=201)
async def create_company(
    data: CompanyCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    if current_user.company_id is not None:
        raise HTTPException(status_code=403, detail="کاربر شرکتی نمی‌تواند شرکت مجزای دیگری ثبت کند.")
    company = Company(**data.model_dump())
    db.add(company)
    await db.flush()
    current_user.company_id = company.id
    await db.flush()
    return company


@router.get("/companies", response_model=list[CompanyResponse])
async def list_companies(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(Company).order_by(Company.created_at.desc())
    if current_user.company_id is not None:
        q = q.where(Company.id == current_user.company_id)
    return list((await db.execute(q)).scalars().all())


@router.patch("/company", response_model=CompanyResponse)
async def update_company_policies(
    data: CompanyPolicyUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.company_id:
        raise HTTPException(status_code=400, detail="شرکتی برای این حساب تعریف نشده است.")
    comp = (await db.execute(select(Company).where(Company.id == current_user.company_id))).scalar_one_or_none()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")

    old_vals = {
        "auto_confirm_threshold": comp.auto_confirm_threshold,
        "review_threshold": comp.review_threshold,
        "expense_approval_limit": float(comp.expense_approval_limit),
    }
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(comp, k, v)
    await db.flush()

    await CaseService(db).log_action(
        case_id=None,
        company_id=comp.id,
        entity_type="company_policy",
        entity_id=str(comp.id),
        action="policy_updated",
        actor_type="user",
        user_id=current_user.id,
        old_value=old_vals,
        new_value=data.model_dump(exclude_unset=True),
        reasoning="سیاست‌ها و آستانه‌های تطبیق سازمان به‌روزرسانی شد",
    )
    return comp


@router.get("/users", response_model=list[UserResponse])
async def list_company_users(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, None)
    q = select(User).order_by(User.created_at.desc())
    if cid:
        q = q.where(User.company_id == cid)
    return list((await db.execute(q)).scalars().all())


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, None)
    q = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if cid:
        q = q.where(AuditLog.company_id == cid)
    logs = (await db.execute(q)).scalars().all()
    return [
        {
            "id": str(al.id),
            "financial_case_id": str(al.financial_case_id) if al.financial_case_id else None,
            "entity_type": al.entity_type,
            "entity_id": al.entity_id,
            "action": al.action,
            "actor_type": al.actor_type,
            "ai_model": al.ai_model,
            "confidence_score": al.confidence_score,
            "reasoning": al.reasoning,
            "old_value": al.old_value,
            "new_value": al.new_value,
            "created_at": al.created_at.isoformat(),
        }
        for al in logs
    ]


@router.post("/branches", response_model=BranchResponse, status_code=201)
async def create_branch(
    data: BranchCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    branch = Branch(**payload)
    db.add(branch)
    await db.flush()
    return branch


@router.get("/branches", response_model=list[BranchResponse])
async def list_branches(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(Branch)
    if cid:
        q = q.where(Branch.company_id == cid)
    return list((await db.execute(q)).scalars().all())


@router.post("/cost-centers", response_model=CostCenterResponse, status_code=201)
async def create_cost_center(
    data: CostCenterCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    cc = CostCenter(**payload)
    db.add(cc)
    await db.flush()
    return cc


@router.get("/cost-centers", response_model=list[CostCenterResponse])
async def list_cost_centers(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(CostCenter)
    if cid:
        q = q.where(CostCenter.company_id == cid)
    return list((await db.execute(q)).scalars().all())


@router.post("/projects", response_model=ProjectResponse, status_code=201)
async def create_project(
    data: ProjectCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    project = Project(**payload)
    db.add(project)
    await db.flush()
    return project


@router.get("/projects", response_model=list[ProjectResponse])
async def list_projects(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(Project)
    if cid:
        q = q.where(Project.company_id == cid)
    return list((await db.execute(q)).scalars().all())


@router.post("/finance-accounts", response_model=FinanceAccountResponse, status_code=201)
async def create_finance_account(
    data: FinanceAccountCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    if payload.get("config_json"):
        payload["config_json"] = encrypt_secret_dict(payload["config_json"])
    fa = FinanceAccount(**payload)
    db.add(fa)
    await db.flush()
    return fa


@router.get("/finance-accounts", response_model=list[FinanceAccountResponse])
async def list_finance_accounts(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(FinanceAccount)
    if cid:
        q = q.where(FinanceAccount.company_id == cid)
    return list((await db.execute(q)).scalars().all())


@router.post("/bank-accounts", response_model=BankAccountResponse, status_code=201)
async def create_bank_account(
    data: BankAccountCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    if payload.get("api_config"):
        payload["api_config"] = encrypt_secret_dict(payload["api_config"])
    ba = BankAccount(**payload)
    db.add(ba)
    await db.flush()
    resp = BankAccountResponse.model_validate(ba)
    resp.card_number = mask_sensitive_number(resp.card_number)
    resp.iban = mask_sensitive_number(resp.iban)
    return resp


@router.get("/bank-accounts", response_model=list[BankAccountResponse])
async def list_bank_accounts(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    q = select(BankAccount)
    if cid:
        q = q.where(BankAccount.company_id == cid)
    res = await db.execute(q.order_by(BankAccount.created_at.desc()))
    out = []
    for ba in res.scalars().all():
        resp = BankAccountResponse.model_validate(ba)
        resp.card_number = mask_sensitive_number(resp.card_number)
        resp.iban = mask_sensitive_number(resp.iban)
        out.append(resp)
    return out
