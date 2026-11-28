"""Accounting service - Double-entry vouchers, preview, and idempotent ERP SyncJobs."""

import uuid
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.accounting import get_erp_adapter
from app.models.accounting_entry import AccountingEntry, SyncJob
from app.models.base import utcnow
from app.models.financial_case import FinancialCase
from app.models.party import Party
from app.services.counter_service import next_sequence_value
from app.services.notification_service import NotificationService

EXPENSE_ACCOUNT_MAP = {
    "office_supplies": "6110 - هزینه ملزومات و لوازم اداری",
    "travel": "6120 - هزینه سفر و حمل و نقل",
    "salary": "6130 - هزینه حقوق و دستمزد",
    "utilities": "6140 - هزینه آب، برق و مخابرات",
    "marketing": "6150 - هزینه تبلیغات و بازاریابی",
    "rent": "6160 - هزینه اجاره",
    "equipment": "1210 - دارایی ثابت و تجهیزات",
    "services": "6170 - هزینه خدمات و مشاوره",
    "inventory": "1140 - موجودی کالا",
    "tax_fees": "6180 - مالیات و عوارض",
    "other": "6190 - سایر هزینه‌های عملیاتی",
}


class AccountingService:
    """Creates, previews, posts, and idempotently syncs vouchers to accounting software."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _next_entry_number(self) -> str:
        existing_count = (await self.db.execute(select(func.count(AccountingEntry.id)))).scalar() or 0
        seq = await next_sequence_value(self.db, "accounting_entry_number", initial_floor=existing_count)
        return f"DOC-{seq:06d}"

    async def generate_entry_for_case(
        self,
        case: FinancialCase,
        auto_post: bool = False,
        user_id: Optional[uuid.UUID] = None,
        erp_system: Optional[str] = None,
    ) -> Optional[AccountingEntry]:
        if not case.amount or float(case.amount) <= 0:
            return None

        existing_res = await self.db.execute(
            select(AccountingEntry).where(AccountingEntry.financial_case_id == case.id)
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            return existing

        party_name = "طرف حساب نامشخص"
        if case.matched_party_id:
            party = (await self.db.execute(select(Party).where(Party.id == case.matched_party_id))).scalar_one_or_none()
            if party:
                party_name = party.name

        if case.direction == "inbound":
            entry_type = "receipt"
            debit_account = "1110 - موجودی نقد و بانک"
            credit_account = f"1130 - حساب‌های دریافتنی ({party_name})"
            desc = case.description or f"دریافت وجه از {party_name} - پرونده #{case.case_number}"
        else:
            entry_type = "payment"
            if case.matched_invoice_id:
                debit_account = f"2110 - حساب‌های پرداختنی ({party_name})"
            else:
                debit_account = EXPENSE_ACCOUNT_MAP.get(case.expense_category or "other", EXPENSE_ACCOUNT_MAP["other"])
            credit_account = "1110 - موجودی نقد و بانک"
            desc = case.description or f"پرداخت / هزینه به {party_name} - پرونده #{case.case_number}"

        entry = AccountingEntry(
            company_id=case.company_id,
            financial_case_id=case.id,
            entry_number=await self._next_entry_number(),
            entry_type=entry_type,
            debit_account=debit_account,
            credit_account=credit_account,
            amount=float(case.amount),
            cost_center_id=case.cost_center_id,
            project_id=case.project_id,
            description=desc,
            entry_date=utcnow(),
            is_posted=auto_post,
            posted_at=utcnow() if auto_post else None,
            erp_system=erp_system,
            created_by=user_id,
            approved_by=user_id if auto_post else None,
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def create_manual_entry(self, data: dict) -> AccountingEntry:
        entry = AccountingEntry(
            company_id=data.get("company_id"),
            financial_case_id=data.get("financial_case_id"),
            entry_number=await self._next_entry_number(),
            entry_type=data.get("entry_type", "journal"),
            debit_account=data["debit_account"],
            credit_account=data["credit_account"],
            amount=data["amount"],
            cost_center_id=data.get("cost_center_id"),
            project_id=data.get("project_id"),
            description=data.get("description"),
            entry_date=data["entry_date"],
            erp_system=data.get("erp_system"),
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def list_entries(
        self,
        company_id: Optional[uuid.UUID] = None,
        is_posted: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AccountingEntry], int]:
        q = select(AccountingEntry)
        cq = select(func.count(AccountingEntry.id))
        if company_id:
            q = q.where(AccountingEntry.company_id == company_id)
            cq = cq.where(AccountingEntry.company_id == company_id)
        if is_posted is not None:
            q = q.where(AccountingEntry.is_posted == is_posted)
            cq = cq.where(AccountingEntry.is_posted == is_posted)

        total = (await self.db.execute(cq)).scalar() or 0
        res = await self.db.execute(
            q.order_by(AccountingEntry.created_at.desc()).offset(offset).limit(limit)
        )
        return list(res.scalars().all()), total

    async def preview_erp_sync(self, entry_id: uuid.UUID, erp_system: str) -> Optional[dict[str, Any]]:
        entry = (await self.db.execute(select(AccountingEntry).where(AccountingEntry.id == entry_id))).scalar_one_or_none()
        if not entry:
            return None
        adapter = get_erp_adapter(erp_system)
        payload = await adapter.format_voucher(entry)
        return {
            "entry_id": str(entry.id),
            "entry_number": entry.entry_number,
            "erp_system": erp_system,
            "idempotency_key": f"{entry.id}:{erp_system.lower()}",
            "already_synced": entry.posted_to_erp and entry.erp_system == erp_system,
            "payload": payload,
        }

    async def sync_entry_to_erp(
        self,
        entry_id: uuid.UUID,
        erp_system: str,
        user_id: Optional[uuid.UUID] = None,
    ) -> tuple[Optional[AccountingEntry], Optional[SyncJob]]:
        """Post entry and execute an idempotent SyncJob so retries never duplicate vouchers."""
        entry = (await self.db.execute(select(AccountingEntry).where(AccountingEntry.id == entry_id))).scalar_one_or_none()
        if not entry:
            return None, None

        idem_key = f"{entry.id}:{erp_system.lower()}"
        job = (await self.db.execute(select(SyncJob).where(SyncJob.idempotency_key == idem_key))).scalar_one_or_none()
        if job and job.status == "succeeded":
            # Idempotent guard: already synced cleanly; do not duplicate in target ERP
            return entry, job

        adapter = get_erp_adapter(erp_system)
        payload = await adapter.format_voucher(entry)

        if not job:
            job = SyncJob(
                company_id=entry.company_id,
                accounting_entry_id=entry.id,
                erp_system=erp_system.lower(),
                idempotency_key=idem_key,
                status="previewed",
                payload_preview=payload,
                created_by=user_id,
            )
            self.db.add(job)
            await self.db.flush()

        try:
            sync_res = await adapter.export_entry(entry)
            entry.is_posted = True
            entry.posted_at = entry.posted_at or utcnow()
            entry.approved_by = user_id or entry.approved_by
            entry.erp_system = erp_system.lower()
            entry.erp_reference = sync_res.get("erp_reference")
            entry.posted_to_erp = bool(sync_res.get("synced"))

            job.status = "succeeded"
            job.payload_preview = sync_res.get("payload") or payload
            job.external_reference = sync_res.get("erp_reference")
            job.error_message = None
            await self.db.flush()
        except Exception as exc:
            job.status = "failed"
            job.retry_count += 1
            job.error_message = str(exc)
            await NotificationService(self.db).notify(
                company_id=entry.company_id,
                notification_type="sync_failed",
                title=f"خطا در همگام‌سازی سند {entry.entry_number}",
                message=str(exc),
                severity="high",
                related_case_id=entry.financial_case_id,
            )
            await self.db.flush()

        return entry, job

    async def list_sync_jobs(self, company_id: Optional[uuid.UUID] = None, limit: int = 50) -> list[SyncJob]:
        q = select(SyncJob).order_by(SyncJob.created_at.desc()).limit(limit)
        if company_id:
            q = q.where(SyncJob.company_id == company_id)
        return list((await self.db.execute(q)).scalars().all())
