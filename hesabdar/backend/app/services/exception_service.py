"""Exception Management service - Detects and resolves financial control anomalies."""

import uuid
from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.enums import ExceptionStatus, ExceptionType, SeverityLevel
from app.models.base import utcnow
from app.models.company import Company
from app.models.exception import FinancialException
from app.models.financial_case import FinancialCase
from app.models.party import Party


class ExceptionService:
    """Evaluates financial control rules and manages exception lifecycle."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_exception(
        self,
        exception_type: str,
        description: str,
        company_id: Optional[uuid.UUID] = None,
        financial_case_id: Optional[uuid.UUID] = None,
        severity: str = SeverityLevel.MEDIUM.value,
        priority: int = 1,
        related_entity_type: Optional[str] = None,
        related_entity_id: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> FinancialException:
        """Create an exception if an open one of the same type doesn't already exist on the case."""
        if financial_case_id:
            existing_q = await self.db.execute(
                select(FinancialException).where(
                    FinancialException.financial_case_id == financial_case_id,
                    FinancialException.exception_type == exception_type,
                    FinancialException.status.in_(
                        [ExceptionStatus.OPEN.value, ExceptionStatus.ACKNOWLEDGED.value, ExceptionStatus.IN_PROGRESS.value]
                    ),
                )
            )
            existing = existing_q.scalar_one_or_none()
            if existing:
                existing.description = description
                existing.details = details or existing.details
                await self.db.flush()
                return existing

        exc = FinancialException(
            company_id=company_id,
            financial_case_id=financial_case_id,
            exception_type=exception_type,
            severity=severity,
            description=description,
            status=ExceptionStatus.OPEN.value,
            priority=priority,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            details=details,
        )
        self.db.add(exc)
        await self.db.flush()
        return exc

    async def evaluate_case_controls(
        self,
        case: FinancialCase,
        evidence_items: list,
        candidate_invoices: list[dict],
        best_invoice: Optional[dict],
        party: Optional[Party],
        confidence_score: float,
        currency_ambiguous: bool = False,
    ) -> list[FinancialException]:
        """Run financial control checks on a case and emit exceptions for anomalies."""
        created: list[FinancialException] = []
        amount = float(case.amount or 0.0)

        # Load company limits if available
        approval_limit = settings.DEFAULT_EXPENSE_APPROVAL_LIMIT_IRR
        unusual_mult = 2.5
        review_threshold = settings.REVIEW_THRESHOLD
        if case.company_id:
            comp_res = await self.db.execute(select(Company).where(Company.id == case.company_id))
            comp = comp_res.scalar_one_or_none()
            if comp:
                approval_limit = float(comp.expense_approval_limit)
                unusual_mult = float(comp.unusual_expense_multiplier)
                review_threshold = float(comp.review_threshold)

        # 1. Transaction with no evidence
        if case.bank_transaction_id and not evidence_items and not best_invoice:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.NO_EVIDENCE.value,
                    description=f"تراکنش بانکی به مبلغ {amount:,.0f} ریال بدون مدرک یا سند پشتیبان است.",
                    company_id=case.company_id,
                    financial_case_id=case.id,
                    severity=SeverityLevel.HIGH.value if amount >= approval_limit else SeverityLevel.MEDIUM.value,
                    priority=3,
                    details={"amount_irr": amount},
                )
            )

        # 2. Ambiguous currency (unit missing between Rial and Toman)
        if currency_ambiguous:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.CURRENCY_AMBIGUOUS.value,
                    description="واحد پول (ریال یا تومان) در متن مدرک صراحتاً ذکر نشده و نیاز به تأیید دارد.",
                    company_id=case.company_id,
                    financial_case_id=case.id,
                    severity=SeverityLevel.MEDIUM.value,
                    priority=2,
                )
            )

        # Check if multiple explicitly referenced invoices form an intentional batch settlement
        ref_matched = [c for c in candidate_invoices if c.get("ref_matched")]
        is_batch_match = (
            len(ref_matched) >= 2
            and amount > 0
            and abs(sum(float(c["remaining"]) for c in ref_matched) - amount) < max(1.0, amount * 0.01)
        )

        # 3. Multiple competing invoices found for one transaction (when NOT an intentional batch)
        if len(candidate_invoices) >= 2 and not is_batch_match:
            top_two_close = abs(candidate_invoices[0]["score"] - candidate_invoices[1]["score"]) <= 5
            if top_two_close:
                created.append(
                    await self.create_exception(
                        exception_type=ExceptionType.DUPLICATE_INVOICE.value,
                        description=(
                            f"چند فاکتور مشابه برای این تراکنش پیدا شد: "
                            f"#{candidate_invoices[0]['invoice_number']} و #{candidate_invoices[1]['invoice_number']}"
                        ),
                        company_id=case.company_id,
                        financial_case_id=case.id,
                        severity=SeverityLevel.HIGH.value,
                        priority=3,
                        details={"candidates": [c["invoice_number"] for c in candidate_invoices[:3]]},
                    )
                )

        # 4. Amount mismatch with matched invoice (unless matched as a valid batch)
        if best_invoice and amount > 0 and not is_batch_match:
            rem = float(best_invoice["remaining"])
            if abs(amount - rem) >= 1 and abs(amount - rem) / max(rem, 1) >= 0.01:
                created.append(
                    await self.create_exception(
                        exception_type=ExceptionType.AMOUNT_MISMATCH.value,
                        description=(
                            f"مبلغ تراکنش ({amount:,.0f} ریال) با مانده فاکتور #{best_invoice['invoice_number']} "
                            f"({rem:,.0f} ریال) متفاوت است."
                        ),
                        company_id=case.company_id,
                        financial_case_id=case.id,
                        severity=SeverityLevel.HIGH.value,
                        priority=3,
                        details={"tx_amount": amount, "invoice_remaining": rem},
                    )
                )

        # 5. Payment over company approval ceiling
        if case.direction == "outbound" and amount > approval_limit:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.OVER_LIMIT.value,
                    description=(
                        f"پرداخت خروجی ({amount:,.0f} ریال) از سقف مجاز خودکار شرکت "
                        f"({approval_limit:,.0f} ریال) بیشتر است و نیاز به تأیید مدیر دارد."
                    ),
                    company_id=case.company_id,
                    financial_case_id=case.id,
                    severity=SeverityLevel.HIGH.value,
                    priority=4,
                    details={"amount_irr": amount, "limit_irr": approval_limit},
                )
            )

        # 6. New / unverified vendor
        if case.direction == "outbound" and party and party.type == "vendor" and not party.is_verified_vendor:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.NEW_VENDOR.value,
                    description=f"فروشنده «{party.name}» جدید یا تأییدنشده است و نیاز به کنترل اولیه دارد.",
                    company_id=case.company_id,
                    financial_case_id=case.id,
                    severity=SeverityLevel.MEDIUM.value,
                    priority=2,
                    related_entity_type="party",
                    related_entity_id=str(party.id),
                )
            )

        # 7. Unusual expense compared to historical baseline
        if case.direction == "outbound" and amount > 0 and (party or case.expense_category):
            hist_q = select(func.avg(FinancialCase.amount), func.count(FinancialCase.id)).where(
                FinancialCase.id != case.id,
                FinancialCase.direction == "outbound",
                FinancialCase.amount.is_not(None),
            )
            if case.company_id:
                hist_q = hist_q.where(FinancialCase.company_id == case.company_id)
            if party:
                hist_q = hist_q.where(FinancialCase.matched_party_id == party.id)
            elif case.expense_category:
                hist_q = hist_q.where(FinancialCase.expense_category == case.expense_category)

            avg_amt, cnt = (await self.db.execute(hist_q)).one()
            if cnt and cnt >= 2 and avg_amt and amount > float(avg_amt) * unusual_mult:
                created.append(
                    await self.create_exception(
                        exception_type=ExceptionType.UNUSUAL_EXPENSE.value,
                        description=(
                            f"هزینه غیرعادی: مبلغ {amount:,.0f} ریال بیش از {unusual_mult} برابر "
                            f"میانگین سابقه ({float(avg_amt):,.0f} ریال) است."
                        ),
                        company_id=case.company_id,
                        financial_case_id=case.id,
                        severity=SeverityLevel.HIGH.value,
                        priority=3,
                        details={"amount_irr": amount, "historical_avg_irr": float(avg_amt)},
                    )
                )

        # 8. Low confidence unmatched transaction
        if case.bank_transaction_id and confidence_score < review_threshold and not best_invoice:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.UNMATCHED_TRANSACTION.value,
                    description=f"تراکنش بانکی به مبلغ {amount:,.0f} ریال با اطمینان کافی ({confidence_score:.1f}%) تطبیق نیافت.",
                    company_id=case.company_id,
                    financial_case_id=case.id,
                    severity=SeverityLevel.MEDIUM.value,
                    priority=2,
                    details={"confidence_score": confidence_score},
                )
            )

        return created

    async def flag_stale_missing_payments(self, company_id: Optional[uuid.UUID] = None) -> list[FinancialException]:
        """Detect employee receipts/expense cases waiting too long without a bank transaction."""
        cutoff = utcnow() - timedelta(days=settings.MISSING_PAYMENT_ALERT_DAYS)
        q = select(FinancialCase).where(
            FinancialCase.origin_type == "employee_expense",
            FinancialCase.bank_transaction_id.is_(None),
            FinancialCase.status.in_(["new", "processing", "pending_approval", "evidence_found"]),
            FinancialCase.created_at <= cutoff,
        )
        if company_id:
            q = q.where(FinancialCase.company_id == company_id)

        cases = (await self.db.execute(q)).scalars().all()
        created: list[FinancialException] = []
        for c in cases:
            created.append(
                await self.create_exception(
                    exception_type=ExceptionType.MISSING_PAYMENT.value,
                    description=f"رسید هزینه پرونده #{c.case_number} ثبت شده ولی پرداخت بانکی متناظر هنوز پیدا نشده است.",
                    company_id=c.company_id,
                    financial_case_id=c.id,
                    severity=SeverityLevel.MEDIUM.value,
                    priority=2,
                )
            )
        return created

    async def list_exceptions(
        self,
        company_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        exception_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[FinancialException], int]:
        q = select(FinancialException)
        cq = select(func.count(FinancialException.id))
        if company_id:
            q = q.where(FinancialException.company_id == company_id)
            cq = cq.where(FinancialException.company_id == company_id)
        if status:
            q = q.where(FinancialException.status == status)
            cq = cq.where(FinancialException.status == status)
        if severity:
            q = q.where(FinancialException.severity == severity)
            cq = cq.where(FinancialException.severity == severity)
        if exception_type:
            q = q.where(FinancialException.exception_type == exception_type)
            cq = cq.where(FinancialException.exception_type == exception_type)

        total = (await self.db.execute(cq)).scalar() or 0
        res = await self.db.execute(
            q.order_by(FinancialException.priority.desc(), FinancialException.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(res.scalars().all()), total

    async def resolve_exception(
        self,
        exception_id: uuid.UUID,
        status: str = ExceptionStatus.RESOLVED.value,
        resolved_by: Optional[uuid.UUID] = None,
        resolution_note: Optional[str] = None,
    ) -> Optional[FinancialException]:
        res = await self.db.execute(select(FinancialException).where(FinancialException.id == exception_id))
        exc = res.scalar_one_or_none()
        if not exc:
            return None
        exc.status = status
        exc.resolved_by = resolved_by
        exc.resolved_at = utcnow()
        exc.resolution_note = resolution_note
        await self.db.flush()
        return exc
