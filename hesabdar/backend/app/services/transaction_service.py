"""Bank Transaction service - Ingestion, deduplication, and ranked linking to pending expense cases."""

import uuid
from datetime import date
from typing import Optional

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import CaseOriginType, CaseStatus
from app.core.normalization import normalize_persian_name
from app.models.bank_account import BankAccount
from app.models.financial_case import FinancialCase
from app.models.party import Party
from app.models.transaction import BankTransaction
from app.services.case_service import CaseService
from app.services.matching_service import MatchingEngine
from app.services.notification_service import NotificationService


class TransactionService:
    """Handles bank transaction ingestion, ranked expense linking, and matching triggers."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.case_service = CaseService(db)

    async def ingest_transaction(self, data: dict) -> tuple[BankTransaction, FinancialCase]:
        auto_match = data.pop("auto_match", True)
        bank_account_id = (
            data["bank_account_id"]
            if isinstance(data["bank_account_id"], uuid.UUID)
            else uuid.UUID(data["bank_account_id"])
        )

        if data.get("reference_number"):
            existing = await self._find_by_reference(data["reference_number"], bank_account_id)
            if existing:
                case_res = await self.db.execute(
                    select(FinancialCase).where(FinancialCase.bank_transaction_id == existing.id)
                )
                return existing, case_res.scalar_one_or_none()

        company_id = data.get("company_id")
        if company_id is None:
            ba = (await self.db.execute(select(BankAccount).where(BankAccount.id == bank_account_id))).scalar_one_or_none()
            if ba:
                company_id = ba.company_id

        transaction = BankTransaction(
            company_id=company_id,
            bank_account_id=bank_account_id,
            amount=data["amount"],
            transaction_type=data["transaction_type"],
            description=data.get("description"),
            reference_number=data.get("reference_number"),
            counterparty_account=data.get("counterparty_account"),
            counterparty_name=data.get("counterparty_name"),
            counterparty_bank=data.get("counterparty_bank"),
            transaction_date=data.get("transaction_date") or date.today(),
            transaction_time=data.get("transaction_time"),
            currency=data.get("currency", "IRR"),
            balance_after=data.get("balance_after"),
            channel=data.get("channel"),
            raw_data=data.get("raw_data"),
        )
        self.db.add(transaction)
        await self.db.flush()

        direction = "inbound" if transaction.transaction_type == "credit" else "outbound"
        case: Optional[FinancialCase] = None

        if direction == "outbound":
            case = await self._find_pending_expense_case(company_id, transaction)
            if case:
                case.bank_transaction_id = transaction.id
                await self.db.flush()
                await self.case_service.log_action(
                    case_id=case.id,
                    company_id=company_id,
                    action="bank_transaction_linked",
                    actor_type="system",
                    new_value={"transaction_id": str(transaction.id), "amount": float(transaction.amount)},
                    reasoning="تراکنش بانکی خروجی به پرونده هزینه ثبت‌شده توسط کارمند متصل شد",
                )

        if case is None:
            case = await self.case_service.create_case(
                company_id=company_id,
                origin_type=CaseOriginType.BANK_TRANSACTION.value,
                bank_transaction_id=transaction.id,
                amount=float(transaction.amount),
                currency=transaction.currency,
                direction=direction,
                description=transaction.description,
                status=CaseStatus.NEW.value,
            )

        if auto_match:
            engine = MatchingEngine(self.db)
            match_res = await engine.match_case(case)
            if match_res.get("needs_human_review"):
                await NotificationService(self.db).notify(
                    company_id=company_id,
                    notification_type="transaction_needs_review",
                    title=f"تراکنش جدید نیازمند بررسی (پرونده #{case.case_number})",
                    message=f"تراکنش به مبلغ {float(transaction.amount):,.0f} ریال با اطمینان {match_res.get('confidence_score', 0):.1f}% ثبت شد.",
                    severity="warning" if match_res.get("exceptions_created") else "info",
                    related_case_id=case.id,
                )

        return transaction, case

    async def _find_pending_expense_case(
        self, company_id: Optional[uuid.UUID], transaction: BankTransaction
    ) -> Optional[FinancialCase]:
        """Score & safely disambiguate pending employee expense cases before linking."""
        tx_amount = float(transaction.amount)
        tx_date = transaction.transaction_date
        q = select(FinancialCase).where(
            FinancialCase.origin_type == CaseOriginType.EMPLOYEE_EXPENSE.value,
            FinancialCase.bank_transaction_id.is_(None),
            FinancialCase.status.in_(
                [CaseStatus.NEW.value, CaseStatus.PENDING_APPROVAL.value, CaseStatus.PROCESSING.value]
            ),
        )
        if company_id:
            q = q.where(FinancialCase.company_id == company_id)

        candidates = (await self.db.execute(q.order_by(FinancialCase.created_at.desc()))).scalars().all()
        scored: list[tuple[float, FinancialCase]] = []

        tx_cp = normalize_persian_name(transaction.counterparty_name or "")
        tx_desc = normalize_persian_name(transaction.description or "")

        for c in candidates:
            if c.amount is None:
                continue
            days_diff = abs((tx_date - c.created_at.date()).days)
            if days_diff > 14:
                continue

            diff = abs(float(c.amount) - tx_amount)
            # Allow exact or up to 200,000 IRR (~20K Toman bank transfer fee) only if description/vendor corroborates
            if diff < 1.0:
                score = 80.0
            elif diff <= 200_000.0 and float(c.amount) >= 1_000_000.0:
                score = 60.0
            else:
                continue

            if c.matched_party_id and tx_cp:
                party = (await self.db.execute(select(Party).where(Party.id == c.matched_party_id))).scalar_one_or_none()
                if party:
                    p_norm = party.normalized_name or normalize_persian_name(party.name)
                    if p_norm and fuzz.partial_ratio(tx_cp, p_norm) >= 75:
                        score += 20.0
            if c.description and tx_desc:
                if fuzz.token_set_ratio(normalize_persian_name(c.description), tx_desc) >= 60:
                    score += 10.0

            score -= days_diff * 0.5
            # Require >= 75 if there was a fee difference
            if diff >= 1.0 and score < 75.0:
                continue
            scored.append((score, c))

        if not scored:
            return None

        scored.sort(key=lambda item: item[0], reverse=True)
        # Ambiguity guard: if two expenses tie closely on score, do not guess silently
        if len(scored) >= 2 and abs(scored[0][0] - scored[1][0]) < 1.0:
            return None
        return scored[0][1]

    async def _find_by_reference(
        self, reference_number: str, bank_account_id: uuid.UUID
    ) -> Optional[BankTransaction]:
        result = await self.db.execute(
            select(BankTransaction).where(
                BankTransaction.reference_number == reference_number,
                BankTransaction.bank_account_id == bank_account_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_transaction(self, transaction_id: uuid.UUID) -> Optional[BankTransaction]:
        result = await self.db.execute(select(BankTransaction).where(BankTransaction.id == transaction_id))
        return result.scalar_one_or_none()

    async def list_transactions(
        self,
        company_id: Optional[uuid.UUID] = None,
        transaction_type: Optional[str] = None,
        bank_account_id: Optional[str | uuid.UUID] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[BankTransaction], int]:
        query = select(BankTransaction)
        count_query = select(func.count(BankTransaction.id))

        if company_id:
            query = query.where(BankTransaction.company_id == company_id)
            count_query = count_query.where(BankTransaction.company_id == company_id)
        if transaction_type:
            query = query.where(BankTransaction.transaction_type == transaction_type)
            count_query = count_query.where(BankTransaction.transaction_type == transaction_type)
        if bank_account_id:
            ba_uuid = bank_account_id if isinstance(bank_account_id, uuid.UUID) else uuid.UUID(bank_account_id)
            query = query.where(BankTransaction.bank_account_id == ba_uuid)
            count_query = count_query.where(BankTransaction.bank_account_id == ba_uuid)
        if date_from:
            query = query.where(BankTransaction.transaction_date >= date_from)
            count_query = count_query.where(BankTransaction.transaction_date >= date_from)
        if date_to:
            query = query.where(BankTransaction.transaction_date <= date_to)
            count_query = count_query.where(BankTransaction.transaction_date <= date_to)

        total = (await self.db.execute(count_query)).scalar() or 0
        result = await self.db.execute(
            query.order_by(BankTransaction.transaction_date.desc(), BankTransaction.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), total
