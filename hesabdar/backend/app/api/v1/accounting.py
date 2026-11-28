"""Accounting & Idempotent ERP Sync API endpoints (Preview, Post, SyncJobs, Retry, Export)."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles, resolve_company_scope
from app.connectors.accounting import get_erp_adapter
from app.core.enums import UserRole
from app.database import get_db
from app.models.accounting_entry import AccountingEntry, SyncJob
from app.models.user import User
from app.schemas.dashboard import AccountingEntryCreate, AccountingEntryResponse
from app.services.accounting_service import AccountingService

router = APIRouter()


@router.post("/entries", response_model=AccountingEntryResponse, status_code=201)
async def create_accounting_entry(
    data: AccountingEntryCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, data.company_id)
    payload = data.model_dump()
    payload["company_id"] = cid
    return await AccountingService(db).create_manual_entry(payload)


@router.get("/entries", response_model=list[AccountingEntryResponse])
async def list_accounting_entries(
    company_id: Optional[uuid.UUID] = None,
    is_posted: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    items, _total = await AccountingService(db).list_entries(
        company_id=cid, is_posted=is_posted, limit=limit, offset=offset
    )
    return items


@router.get("/entries/{entry_id}/preview")
async def preview_entry_for_erp(
    entry_id: uuid.UUID,
    erp_system: str = Query("sepidar"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Preview formatted ERP payload before executing idempotent SyncJob."""
    existing = (await db.execute(select(AccountingEntry).where(AccountingEntry.id == entry_id))).scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Accounting entry not found")
    resolve_company_scope(current_user, existing.company_id)
    return await AccountingService(db).preview_erp_sync(entry_id, erp_system)


@router.post("/entries/{entry_id}/post", response_model=AccountingEntryResponse)
async def post_entry(
    entry_id: uuid.UUID,
    erp_system: str = Query("sepidar"),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(AccountingEntry).where(AccountingEntry.id == entry_id))).scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Accounting entry not found")
    resolve_company_scope(current_user, existing.company_id)

    entry, _job = await AccountingService(db).sync_entry_to_erp(
        entry_id=entry_id, erp_system=erp_system, user_id=current_user.id
    )
    return entry


@router.get("/sync-jobs")
async def list_sync_jobs(
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    jobs = await AccountingService(db).list_sync_jobs(company_id=cid)
    return [
        {
            "id": str(j.id),
            "accounting_entry_id": str(j.accounting_entry_id),
            "erp_system": j.erp_system,
            "idempotency_key": j.idempotency_key,
            "status": j.status,
            "external_reference": j.external_reference,
            "error_message": j.error_message,
            "retry_count": j.retry_count,
            "payload_preview": j.payload_preview,
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]


@router.post("/sync-jobs/{job_id}/retry")
async def retry_sync_job(
    job_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
    db: AsyncSession = Depends(get_db),
):
    job = (await db.execute(select(SyncJob).where(SyncJob.id == job_id))).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="SyncJob not found")
    resolve_company_scope(current_user, job.company_id)

    _entry, updated_job = await AccountingService(db).sync_entry_to_erp(
        entry_id=job.accounting_entry_id, erp_system=job.erp_system, user_id=current_user.id
    )
    return {
        "id": str(updated_job.id),
        "status": updated_job.status,
        "external_reference": updated_job.external_reference,
        "retry_count": updated_job.retry_count,
    }


@router.get("/export/{erp_system}")
async def export_entries_for_erp(
    erp_system: str,
    company_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, company_id)
    items, _ = await AccountingService(db).list_entries(company_id=cid, limit=500)
    adapter = get_erp_adapter(erp_system)
    if erp_system.lower() == "excel":
        csv_text = await adapter.export_batch_csv(items)
        return PlainTextResponse(content=csv_text, media_type="text/csv")
    return {"erp_system": erp_system, "vouchers": [await adapter.format_voucher(e) for e in items]}
