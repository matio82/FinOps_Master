"""Exceptions API endpoints with RBAC & tenant scoping."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.core.enums import UserRole
from app.database import get_db
from app.models.exception import FinancialException
from app.models.user import User
from app.schemas.dashboard import ExceptionList, ExceptionResolve, ExceptionResponse
from app.services.exception_service import ExceptionService

router = APIRouter()


@router.get("", response_model=ExceptionList)
async def list_exceptions(
    company_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    exception_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = ExceptionService(db)
    items, total = await service.list_exceptions(
        company_id=cid,
        status=status,
        severity=severity,
        exception_type=exception_type,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "items": items}


@router.post("/{exception_id}/resolve", response_model=ExceptionResponse)
async def resolve_exception(
    exception_id: uuid.UUID,
    data: ExceptionResolve,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    exc = (await db.execute(select(FinancialException).where(FinancialException.id == exception_id))).scalar_one_or_none()
    if not exc:
        raise HTTPException(status_code=404, detail="Exception not found")
    resolve_company_scope(current_user, exc.company_id)
    service = ExceptionService(db)
    return await service.resolve_exception(
        exception_id=exception_id,
        status=data.status,
        resolved_by=data.resolved_by or current_user.id,
        resolution_note=data.resolution_note,
    )


@router.post("/scan-missing-payments")
async def scan_missing_payments(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    service = ExceptionService(db)
    created = await service.flag_stale_missing_payments(company_id=cid)
    return {"flagged": len(created)}
