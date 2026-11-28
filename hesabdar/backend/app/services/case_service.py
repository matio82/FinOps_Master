"""Financial Case service - Core business logic, atomic numbering, and multi-invoice settlements."""

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import CaseOriginType, CaseStatus, InvalidTransitionError, can_transition
from app.models.audit_log import AuditLog
from app.models.base import utcnow
from app.models.financial_case import FinancialCase, SettlementAllocation
from app.models.invoice import Invoice
from app.services.counter_service import next_sequence_value


class CaseService:
    """Manages lifecycle, multi-invoice settlement allocations, and audit logs of Financial Cases."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_case(
        self,
        company_id: Optional[uuid.UUID] = None,
        origin_type: str = CaseOriginType.BANK_TRANSACTION.value,
        bank_transaction_id: Optional[str | uuid.UUID] = None,
        amount: Optional[float] = None,
        currency: str = "IRR",
        direction: Optional[str] = None,
        description: Optional[str] = None,
        status: str = CaseStatus.NEW.value,
        branch_id: Optional[uuid.UUID] = None,
        cost_center_id: Optional[uuid.UUID] = None,
        project_id: Optional[uuid.UUID] = None,
        expense_category: Optional[str] = None,
        submitted_by: Optional[uuid.UUID] = None,
        matched_party_id: Optional[uuid.UUID] = None,
    ) -> FinancialCase:
        """Create a new financial case with race-safe sequence numbering and initial audit log."""
        max_existing = (await self.db.execute(select(func.max(FinancialCase.case_number)))).scalar() or 0
        case_number = await next_sequence_value(self.db, "financial_case_number", initial_floor=max_existing)

        tx_uuid = (
            bank_transaction_id
            if isinstance(bank_transaction_id, uuid.UUID)
            else (uuid.UUID(bank_transaction_id) if bank_transaction_id else None)
        )

        case = FinancialCase(
            company_id=company_id,
            case_number=case_number,
            origin_type=origin_type,
            bank_transaction_id=tx_uuid,
            status=status,
            direction=direction,
            amount=amount,
            currency=currency,
            description=description,
            branch_id=branch_id,
            cost_center_id=cost_center_id,
            project_id=project_id,
            expense_category=expense_category,
            submitted_by=submitted_by,
            matched_party_id=matched_party_id,
        )
        self.db.add(case)
        await self.db.flush()

        await self.log_action(
            case_id=case.id,
            company_id=company_id,
            action="created",
            actor_type="user" if submitted_by else "system",
            user_id=submitted_by,
            new_value={
                "case_number": case.case_number,
                "origin_type": origin_type,
                "status": status,
                "amount": float(amount) if amount is not None else None,
            },
            reasoning="پرونده مالی جدید ایجاد شد",
        )
        return case

    async def transition(
        self,
        case_id: str | uuid.UUID,
        target_status: str,
        user_id: Optional[str | uuid.UUID] = None,
        notes: Optional[str] = None,
        actor_type: Optional[str] = None,
        reasoning: Optional[str] = None,
    ) -> FinancialCase:
        uid = case_id if isinstance(case_id, uuid.UUID) else uuid.UUID(case_id)
        case = await self.get_case(uid)
        if not case:
            raise ValueError(f"FinancialCase {case_id} not found")

        target = CaseStatus(target_status)
        if case.status_enum == target:
            return case

        if not can_transition(case.status_enum, target):
            raise InvalidTransitionError(case.status_enum, target)

        old_status = case.status
        case.status = target.value
        if target == CaseStatus.FULLY_SETTLED:
            case.settled_at = utcnow()
        if notes:
            case.human_notes = notes

        actor_uuid = (
            user_id if isinstance(user_id, uuid.UUID) else (uuid.UUID(user_id) if user_id else None)
        )
        if target in (CaseStatus.CONFIRMED, CaseStatus.REJECTED) and actor_uuid:
            case.approved_by = actor_uuid

        await self.db.flush()

        await self.log_action(
            case_id=case.id,
            company_id=case.company_id,
            action="status_changed",
            actor_type=actor_type or ("user" if actor_uuid else "system"),
            user_id=actor_uuid,
            old_value={"status": old_status},
            new_value={"status": target.value, "notes": notes},
            reasoning=reasoning or f"تغییر وضعیت از {old_status} به {target.value}",
        )
        return case

    async def reopen_case(
        self,
        case_id: uuid.UUID,
        reason: str,
        user_id: Optional[uuid.UUID] = None,
    ) -> FinancialCase:
        """Reopen a settled or rejected FinancialCase with a mandatory audit reason."""
        if not reason or not reason.strip():
            raise ValueError("برای بازگشایی پرونده بسته، ثبت دلیل الزامی است.")
        case = await self.get_case(case_id)
        if not case:
            raise ValueError(f"FinancialCase {case_id} not found")

        old_status = case.status
        case.status = CaseStatus.NEEDS_REVIEW.value
        case.settled_at = None
        case.human_notes = reason.strip()
        await self.db.flush()

        await self.log_action(
            case_id=case.id,
            company_id=case.company_id,
            action="case_reopened",
            actor_type="user",
            user_id=user_id,
            old_value={"status": old_status},
            new_value={"status": case.status, "reason": reason.strip()},
            reasoning=f"بازگشایی پرونده: {reason.strip()}",
        )
        return case

    async def allocate_settlement(
        self,
        case_id: uuid.UUID,
        invoice_id: uuid.UUID,
        allocated_amount: float,
        allocation_type: str = "auto",
        user_id: Optional[uuid.UUID] = None,
        notes: Optional[str] = None,
    ) -> SettlementAllocation:
        """Allocate case funds to an invoice (supports 1-to-N batch & N-to-1 partial settlements)."""
        case = await self.get_case(case_id)
        if not case:
            raise ValueError(f"FinancialCase {case_id} not found")

        inv_res = await self.db.execute(select(Invoice).where(Invoice.id == invoice_id))
        invoice = inv_res.scalar_one_or_none()
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        existing_res = await self.db.execute(
            select(SettlementAllocation).where(
                SettlementAllocation.financial_case_id == case_id,
                SettlementAllocation.invoice_id == invoice_id,
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            return existing

        # Compute remaining unallocated funds on this case when case.amount is known
        prior_allocated_res = await self.db.execute(
            select(func.coalesce(func.sum(SettlementAllocation.allocated_amount), 0.0)).where(
                SettlementAllocation.financial_case_id == case_id
            )
        )
        prior_allocated = float(prior_allocated_res.scalar() or 0.0)

        cap_by_invoice = max(invoice.remaining_amount, 0.0)
        alloc_amt = min(float(allocated_amount), cap_by_invoice) if cap_by_invoice > 0 else float(allocated_amount)
        if case.amount is not None and float(case.amount) > 0:
            remaining_case_funds = max(float(case.amount) - prior_allocated, 0.0)
            if remaining_case_funds > 0:
                alloc_amt = min(alloc_amt, remaining_case_funds)

        allocation = SettlementAllocation(
            company_id=case.company_id,
            financial_case_id=case.id,
            invoice_id=invoice.id,
            allocated_amount=alloc_amt,
            allocation_type=allocation_type,
            notes=notes,
        )
        self.db.add(allocation)

        old_paid = float(invoice.paid_amount)
        invoice.paid_amount = old_paid + alloc_amt
        if float(invoice.paid_amount) >= float(invoice.total_amount) - 1.0:
            invoice.status = "paid"
        elif float(invoice.paid_amount) > 0:
            invoice.status = "partially_paid"

        if case.matched_invoice_id is None:
            case.matched_invoice_id = invoice.id
        if case.matched_party_id is None and invoice.party_id is not None:
            case.matched_party_id = invoice.party_id
        if case.matched_contract_id is None and invoice.contract_id is not None:
            case.matched_contract_id = invoice.contract_id

        await self.db.flush()

        # Total allocated on the entire FinancialCase determines whether the CASE itself is fully settled
        total_allocated_on_case = prior_allocated + alloc_amt
        case_total = float(case.amount or 0.0)

        if case_total > 0:
            case_fully_allocated = total_allocated_on_case >= (case_total - 1.0)
        else:
            case_fully_allocated = invoice.status == "paid"

        if case_fully_allocated:
            if can_transition(case.status_enum, CaseStatus.FULLY_SETTLED):
                await self.transition(
                    case.id,
                    CaseStatus.FULLY_SETTLED.value,
                    user_id=user_id,
                    actor_type="user" if user_id else "system",
                    reasoning=f"کل مبلغ پرونده تخصیص یافت و فاکتور #{invoice.invoice_number} تسویه شد",
                )
        else:
            if can_transition(case.status_enum, CaseStatus.PARTIALLY_SETTLED):
                await self.transition(
                    case.id,
                    CaseStatus.PARTIALLY_SETTLED.value,
                    user_id=user_id,
                    actor_type="user" if user_id else "system",
                    reasoning=f"تخصیص {alloc_amt:,.0f} ریال به فاکتور #{invoice.invoice_number} (باقیمانده پرونده قابل تخصیص است)",
                )

        await self.log_action(
            case_id=case.id,
            company_id=case.company_id,
            action="settlement_allocated",
            actor_type="user" if user_id else "system",
            user_id=user_id,
            old_value={"invoice_paid_amount": old_paid, "case_allocated": prior_allocated},
            new_value={
                "invoice_id": str(invoice.id),
                "invoice_number": invoice.invoice_number,
                "allocated_amount": alloc_amt,
                "invoice_status": invoice.status,
                "case_total_allocated": total_allocated_on_case,
            },
            reasoning=f"تخصیص مبلغ {alloc_amt:,.0f} ریال به فاکتور {invoice.invoice_number}",
        )
        return allocation

    async def get_case(self, case_id: uuid.UUID) -> Optional[FinancialCase]:
        result = await self.db.execute(
            select(FinancialCase)
            .where(FinancialCase.id == case_id)
            .options(
                selectinload(FinancialCase.bank_transaction),
                selectinload(FinancialCase.evidence_items),
                selectinload(FinancialCase.match_results),
                selectinload(FinancialCase.settlement_allocations),
                selectinload(FinancialCase.accounting_entries),
                selectinload(FinancialCase.exceptions),
                selectinload(FinancialCase.audit_logs),
            )
        )
        return result.scalar_one_or_none()

    async def get_case_by_number(self, case_number: int) -> Optional[FinancialCase]:
        result = await self.db.execute(
            select(FinancialCase).where(FinancialCase.case_number == case_number)
        )
        return result.scalar_one_or_none()

    async def list_cases(
        self,
        company_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        direction: Optional[str] = None,
        origin_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[FinancialCase], int]:
        query = select(FinancialCase)
        count_query = select(func.count(FinancialCase.id))

        if company_id:
            query = query.where(FinancialCase.company_id == company_id)
            count_query = count_query.where(FinancialCase.company_id == company_id)
        if status:
            query = query.where(FinancialCase.status == status)
            count_query = count_query.where(FinancialCase.status == status)
        if direction:
            query = query.where(FinancialCase.direction == direction)
            count_query = count_query.where(FinancialCase.direction == direction)
        if origin_type:
            query = query.where(FinancialCase.origin_type == origin_type)
            count_query = count_query.where(FinancialCase.origin_type == origin_type)

        total = (await self.db.execute(count_query)).scalar() or 0
        result = await self.db.execute(
            query.order_by(FinancialCase.created_at.desc(), FinancialCase.case_number.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), total

    async def log_action(
        self,
        case_id: Optional[uuid.UUID],
        action: str,
        actor_type: str = "system",
        company_id: Optional[uuid.UUID] = None,
        entity_type: str = "financial_case",
        entity_id: Optional[str] = None,
        user_id: Optional[str | uuid.UUID] = None,
        old_value: Optional[dict] = None,
        new_value: Optional[dict] = None,
        confidence_score: Optional[float] = None,
        ai_model: Optional[str] = None,
        matching_rules: Optional[list | dict] = None,
        reasoning: Optional[str] = None,
    ) -> AuditLog:
        actor_uuid = (
            user_id if isinstance(user_id, uuid.UUID) else (uuid.UUID(user_id) if user_id else None)
        )
        log = AuditLog(
            company_id=company_id,
            financial_case_id=case_id,
            entity_type=entity_type,
            entity_id=entity_id or (str(case_id) if case_id else None),
            action=action,
            actor_type=actor_type,
            actor_id=actor_uuid,
            old_value=old_value,
            new_value=new_value,
            confidence_score=confidence_score,
            ai_model=ai_model,
            matching_rules=matching_rules,
            reasoning=reasoning,
        )
        self.db.add(log)
        await self.db.flush()
        return log
