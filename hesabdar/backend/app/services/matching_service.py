"""Matching Engine - Evidence-first bidirectional matching, confidence scoring, and settlement."""

import uuid
from datetime import timedelta
from typing import Any, Optional

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm_client import llm_client
from app.config import settings
from app.core.confidence import ConfidenceCalculator, ConfidenceFactor, build_standard_factors
from app.core.enums import CaseStatus, ExceptionType, InvoiceType
from app.core.normalization import normalize_digits, normalize_persian_name
from app.models.company import Company
from app.models.contract import Contract
from app.models.evidence import Evidence
from app.models.financial_case import FinancialCase
from app.models.invoice import Invoice
from app.models.match_result import MatchResult
from app.models.party import Party
from app.models.transaction import BankTransaction
from app.services.accounting_service import AccountingService
from app.services.case_service import CaseService
from app.services.exception_service import ExceptionService

BLOCKING_EXCEPTIONS = {
    ExceptionType.AMOUNT_MISMATCH.value,
    ExceptionType.DUPLICATE_INVOICE.value,
    ExceptionType.OVER_LIMIT.value,
    ExceptionType.CURRENCY_AMBIGUOUS.value,
    ExceptionType.NEW_VENDOR.value,
    ExceptionType.UNUSUAL_EXPENSE.value,
    ExceptionType.UNAUTHORIZED_SOURCE.value,
}


class MatchingEngine:
    """Evidence-first matching engine connecting transactions, authorized evidence, parties, invoices, and accounting."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.case_service = CaseService(db)
        self.exception_service = ExceptionService(db)
        self.accounting_service = AccountingService(db)

    async def match_case(
        self,
        case: FinancialCase,
        auto_settle: bool = True,
        force_invoice_id: Optional[uuid.UUID] = None,
        force_party_id: Optional[uuid.UUID] = None,
    ) -> dict[str, Any]:
        """Run the full Evidence-first matching pipeline on a FinancialCase."""
        # Configure thresholds from Company policy if available
        auto_threshold = 85.0
        review_threshold = 60.0
        if case.company_id:
            comp = (await self.db.execute(select(Company).where(Company.id == case.company_id))).scalar_one_or_none()
            if comp:
                auto_threshold = float(comp.auto_confirm_threshold)
                review_threshold = float(comp.review_threshold)
        calculator = ConfidenceCalculator(auto_confirm_threshold=auto_threshold, review_threshold=review_threshold)

        # If this is an employee expense case without a bank transaction yet, try linking an outbound transaction first
        transaction: Optional[BankTransaction] = None
        if case.bank_transaction_id:
            transaction = (
                await self.db.execute(select(BankTransaction).where(BankTransaction.id == case.bank_transaction_id))
            ).scalar_one_or_none()
        elif case.origin_type == "employee_expense":
            transaction = await self._find_matching_outbound_transaction(case)
            if transaction:
                case.bank_transaction_id = transaction.id
                await self.db.flush()

        # Load attached evidence + search unlinked authorized company evidence
        evidence_items = await self._gather_and_link_evidence(case, transaction)
        evidence_signals = self._merge_evidence_signals(evidence_items, transaction)

        # Resolve Party
        party_matches = await self._match_parties(case, transaction, evidence_signals, force_party_id)
        best_party = party_matches[0] if party_matches else None
        party_obj = None
        if best_party:
            party_obj = (
                await self.db.execute(select(Party).where(Party.id == uuid.UUID(best_party["id"])))
            ).scalar_one_or_none()

        # Resolve Invoice & Contract
        invoice_matches = await self._match_invoices(
            case, transaction, evidence_signals, best_party, force_invoice_id
        )
        best_invoice = invoice_matches[0] if invoice_matches else None

        # Backfill party from matched invoice if party wasn't matched directly
        if not best_party and best_invoice and best_invoice.get("party_id"):
            p_res = await self.db.execute(select(Party).where(Party.id == uuid.UUID(best_invoice["party_id"])))
            party_obj = p_res.scalar_one_or_none()
            if party_obj:
                best_party = {
                    "id": str(party_obj.id),
                    "name": party_obj.name,
                    "type": "invoice_party",
                    "score": 90,
                }

        matched_contract_id = await self._resolve_contract_id(
            case, best_invoice, evidence_signals, party_obj
        )

        # Compute Confidence Score honestly
        factors, currency_ambiguous = self._compute_factors(
            case, transaction, evidence_items, evidence_signals, best_party, best_invoice, invoice_matches
        )
        result = calculator.compute(factors)

        # Persist MatchResult rows
        primary_ev_id = evidence_items[0].id if evidence_items else None
        if best_party:
            await self._save_match(case, "party", "party", best_party["id"], result.score, result.to_dict(), primary_ev_id)
        if best_invoice:
            await self._save_match(case, best_invoice["type"], "invoice", best_invoice["id"], result.score, result.to_dict(), primary_ev_id)

        # Update Case fields
        ai_model_tag = f"{llm_client.last_model_used or llm_client.active_provider_name} ({settings.AI_LOGIC_VERSION})"
        case.confidence_score = result.score
        case.confidence_details = result.to_dict()
        case.ai_model = ai_model_tag
        case.ai_interpretation = self._build_interpretation(
            case, transaction, evidence_items, best_party, best_invoice, result
        )
        if best_party:
            case.matched_party_id = uuid.UUID(best_party["id"])
        if best_invoice:
            case.matched_invoice_id = uuid.UUID(best_invoice["id"])
        if matched_contract_id:
            case.matched_contract_id = matched_contract_id

        # Run financial controls & exception detection
        exceptions_created = await self.exception_service.evaluate_case_controls(
            case=case,
            evidence_items=evidence_items,
            candidate_invoices=invoice_matches,
            best_invoice=best_invoice,
            party=party_obj,
            confidence_score=result.score,
            currency_ambiguous=currency_ambiguous,
        )
        exc_types = [e.exception_type for e in exceptions_created]
        has_blocking = any(et in BLOCKING_EXCEPTIONS for et in exc_types)

        # Determine Case Status & execute auto-accounting/settlement when clean
        classification = calculator.classify(result)
        rules_used = [
            f"{f.name}:{'PASS' if f.passed else ('FAIL' if f.passed is False else 'UNKNOWN')}"
            for f in factors
        ]

        if classification == "auto_confirm" and not has_blocking and transaction is not None:
            case.status = CaseStatus.CONFIRMED.value
            await self.db.flush()
            if auto_settle:
                await self.accounting_service.generate_entry_for_case(case, auto_post=False)
                ref_matched_invoices = [m for m in invoice_matches if m.get("ref_matched")]
                if len(ref_matched_invoices) > 1:
                    # Batch settlement across multiple explicitly referenced invoices
                    remaining_funds = float(transaction.amount)
                    for inv_m in ref_matched_invoices:
                        if remaining_funds <= 0:
                            break
                        alloc = min(remaining_funds, float(inv_m["remaining"]))
                        if alloc > 0:
                            await self.case_service.allocate_settlement(
                                case_id=case.id,
                                invoice_id=uuid.UUID(inv_m["id"]),
                                allocated_amount=alloc,
                                allocation_type="auto",
                                notes=f"تسویه تجمیعی خودکار برای فاکتور #{inv_m['invoice_number']}",
                            )
                            remaining_funds -= alloc
                elif best_invoice:
                    await self.case_service.allocate_settlement(
                        case_id=case.id,
                        invoice_id=uuid.UUID(best_invoice["id"]),
                        allocated_amount=float(transaction.amount),
                        allocation_type="auto",
                        notes="تطبیق خودکار بر اساس شواهد معتبر و تراکنش بانکی",
                    )
        elif has_blocking and classification == "auto_confirm":
            case.status = CaseStatus.PENDING_APPROVAL.value
        elif classification == "needs_review" or (case.origin_type == "employee_expense" and transaction is None):
            case.status = (
                CaseStatus.PENDING_APPROVAL.value
                if case.origin_type == "employee_expense" and transaction is None
                else CaseStatus.NEEDS_REVIEW.value
            )
        else:
            case.status = CaseStatus.MISMATCH.value

        await self.db.flush()

        await self.case_service.log_action(
            case_id=case.id,
            company_id=case.company_id,
            action="ai_matched",
            actor_type="ai",
            new_value={
                "status": case.status,
                "confidence_score": result.score,
                "matched_party_id": str(case.matched_party_id) if case.matched_party_id else None,
                "matched_invoice_id": str(case.matched_invoice_id) if case.matched_invoice_id else None,
                "exceptions": exc_types,
            },
            confidence_score=result.score,
            ai_model=ai_model_tag,
            matching_rules=rules_used,
            reasoning=case.ai_interpretation,
        )

        return {
            "case_id": case.id,
            "status": case.status,
            "confidence_score": result.score,
            "classification": classification,
            "reasons": result.reasons,
            "warnings": result.warnings,
            "matched_party_id": case.matched_party_id,
            "matched_invoice_id": case.matched_invoice_id,
            "matched_contract_id": case.matched_contract_id,
            "needs_human_review": case.status in (CaseStatus.NEEDS_REVIEW.value, CaseStatus.PENDING_APPROVAL.value, CaseStatus.MISMATCH.value),
            "exceptions_created": exc_types,
        }

    async def _find_matching_outbound_transaction(self, case: FinancialCase) -> Optional[BankTransaction]:
        """For employee expense cases created from receipts, search matching outbound bank debits."""
        if not case.amount:
            return None
        target_amt = abs(float(case.amount))
        q = select(BankTransaction).where(BankTransaction.transaction_type == "debit")
        if case.company_id:
            q = q.where(BankTransaction.company_id == case.company_id)

        txs = (await self.db.execute(q.order_by(BankTransaction.transaction_date.desc()).limit(100))).scalars().all()
        for tx in txs:
            # Skip already linked transactions
            linked = (
                await self.db.execute(
                    select(FinancialCase.id).where(FinancialCase.bank_transaction_id == tx.id)
                )
            ).first()
            if linked:
                continue
            if abs(float(tx.amount) - target_amt) < 1.0:
                return tx
        return None

    async def _gather_and_link_evidence(
        self, case: FinancialCase, transaction: Optional[BankTransaction]
    ) -> list[Evidence]:
        """Collect evidence attached to the case plus discover unlinked authorized evidence."""
        attached_q = select(Evidence).where(
            Evidence.financial_case_id == case.id,
            Evidence.is_authorized_source.is_(True),
        )
        attached = list((await self.db.execute(attached_q)).scalars().all())

        if not transaction:
            return attached

        # Search unlinked authorized evidence from ±14 days matching amount, ref, or invoice
        tx_amount = abs(float(transaction.amount))
        start_dt = transaction.transaction_date - timedelta(days=14)
        end_dt = transaction.transaction_date + timedelta(days=14)

        unlinked_q = select(Evidence).where(
            Evidence.financial_case_id.is_(None),
            Evidence.is_authorized_source.is_(True),
            Evidence.created_at >= start_dt,
            Evidence.created_at <= end_dt + timedelta(days=1),
        )
        if case.company_id:
            unlinked_q = unlinked_q.where(Evidence.company_id == case.company_id)

        candidates = (await self.db.execute(unlinked_q)).scalars().all()
        for ev in candidates:
            ext = ev.extracted_data or {}
            cand_amts = ext.get("candidate_amounts_irr") or []
            if ev.normalized_amount_irr and float(ev.normalized_amount_irr) not in cand_amts:
                cand_amts.append(float(ev.normalized_amount_irr))

            amt_hits = any(abs(float(a) - tx_amount) < 1.0 or abs(float(a) - tx_amount) / max(tx_amount, 1) < 0.02 for a in cand_amts)
            ref_hits = (
                transaction.reference_number
                and transaction.reference_number in (ext.get("tracking_numbers") or [])
            )
            if amt_hits or ref_hits:
                ev.financial_case_id = case.id
                attached.append(ev)

        await self.db.flush()
        return attached

    def _merge_evidence_signals(
        self, evidence_items: list[Evidence], transaction: Optional[BankTransaction]
    ) -> dict[str, Any]:
        """Combine extracted structured signals from all evidence items & tx description."""
        invoice_refs: list[str] = []
        tracking_refs: list[str] = []
        contract_refs: list[str] = []
        party_names: list[str] = []
        candidate_amounts: list[float] = []
        currency_ambiguous = False

        for ev in evidence_items:
            ext = ev.extracted_data or {}
            for r in ext.get("invoice_references") or []:
                if r not in invoice_refs:
                    invoice_refs.append(str(r))
            if ext.get("invoice_reference") and str(ext["invoice_reference"]) not in invoice_refs:
                invoice_refs.append(str(ext["invoice_reference"]))

            for t in ext.get("tracking_numbers") or []:
                if t not in tracking_refs:
                    tracking_refs.append(str(t))
            if ext.get("tracking_number") and str(ext["tracking_number"]) not in tracking_refs:
                tracking_refs.append(str(ext["tracking_number"]))

            for c in ext.get("contract_references") or []:
                if c not in contract_refs:
                    contract_refs.append(str(c))

            for key in ("party_name", "vendor_name"):
                if ext.get(key) and ext[key] not in party_names:
                    party_names.append(ext[key])

            for a in ext.get("candidate_amounts_irr") or []:
                if float(a) not in candidate_amounts:
                    candidate_amounts.append(float(a))
            if ev.normalized_amount_irr and float(ev.normalized_amount_irr) not in candidate_amounts:
                candidate_amounts.append(float(ev.normalized_amount_irr))
            if ext.get("currency_ambiguous"):
                currency_ambiguous = True

        if transaction and transaction.description:
            from app.core.normalization import extract_invoice_references, extract_tracking_numbers

            for r in extract_invoice_references(transaction.description):
                if r not in invoice_refs:
                    invoice_refs.append(r)
            for t in extract_tracking_numbers(transaction.description):
                if t not in tracking_refs:
                    tracking_refs.append(t)

        return {
            "invoice_refs": invoice_refs,
            "tracking_refs": tracking_refs,
            "contract_refs": contract_refs,
            "party_names": party_names,
            "candidate_amounts": candidate_amounts,
            "currency_ambiguous": currency_ambiguous,
        }

    async def _match_parties(
        self,
        case: FinancialCase,
        transaction: Optional[BankTransaction],
        signals: dict[str, Any],
        force_party_id: Optional[uuid.UUID] = None,
    ) -> list[dict[str, Any]]:
        """Find parties using exact identifiers (ID/account/phone/IBAN) and Persian fuzzy name similarity."""
        if force_party_id:
            p = (await self.db.execute(select(Party).where(Party.id == force_party_id))).scalar_one_or_none()
            if p:
                return [{"id": str(p.id), "name": p.name, "type": "manual", "score": 100}]

        if case.matched_party_id:
            p = (await self.db.execute(select(Party).where(Party.id == case.matched_party_id))).scalar_one_or_none()
            if p:
                return [{"id": str(p.id), "name": p.name, "type": "existing", "score": 95}]

        q = select(Party)
        if case.company_id:
            q = q.where(Party.company_id == case.company_id)
        parties = (await self.db.execute(q)).scalars().all()

        matches: list[dict[str, Any]] = []
        tx_acc = normalize_digits(transaction.counterparty_account or "") if transaction else ""
        names_to_check = list(signals["party_names"])
        if transaction and transaction.counterparty_name:
            names_to_check.insert(0, transaction.counterparty_name)

        for party in parties:
            if tx_acc and tx_acc in (
                normalize_digits(party.phone or ""),
                normalize_digits(party.bank_account_number or ""),
                normalize_digits(party.iban or ""),
                normalize_digits(party.card_number or ""),
            ):
                matches.append({"id": str(party.id), "name": party.name, "type": "account_match", "score": 100})
                continue

            p_norm = party.normalized_name or normalize_persian_name(party.name)
            best_sim = 0.0
            for candidate_name in names_to_check:
                c_norm = normalize_persian_name(candidate_name)
                if not c_norm or not p_norm:
                    continue
                sim = max(fuzz.token_sort_ratio(c_norm, p_norm), fuzz.partial_ratio(c_norm, p_norm))
                best_sim = max(best_sim, sim)

            if best_sim >= 75:
                matches.append({"id": str(party.id), "name": party.name, "type": "name_match", "score": best_sim})

        matches.sort(key=lambda x: x["score"], reverse=True)
        return matches

    async def _match_invoices(
        self,
        case: FinancialCase,
        transaction: Optional[BankTransaction],
        signals: dict[str, Any],
        best_party: Optional[dict[str, Any]],
        force_invoice_id: Optional[uuid.UUID] = None,
    ) -> list[dict[str, Any]]:
        """Find invoices prioritizing explicit evidence references, then amount & date proximity."""
        if force_invoice_id:
            inv = (await self.db.execute(select(Invoice).where(Invoice.id == force_invoice_id))).scalar_one_or_none()
            if inv:
                return [{
                    "id": str(inv.id),
                    "invoice_number": inv.invoice_number,
                    "amount": float(inv.total_amount),
                    "remaining": inv.remaining_amount,
                    "issue_date": inv.issue_date,
                    "type": "manual",
                    "score": 100,
                    "party_id": str(inv.party_id) if inv.party_id else None,
                    "contract_id": str(inv.contract_id) if inv.contract_id else None,
                    "ref_matched": True,
                }]

        q = select(Invoice).where(Invoice.status.notin_(["paid", "cancelled"]))
        if case.company_id:
            q = q.where(Invoice.company_id == case.company_id)
        if case.direction == "inbound":
            q = q.where(Invoice.invoice_type == InvoiceType.SALES.value)
        elif case.direction == "outbound":
            q = q.where(Invoice.invoice_type == InvoiceType.PURCHASE.value)

        invoices = (await self.db.execute(q)).scalars().all()
        target_amount = abs(float(transaction.amount)) if transaction else abs(float(case.amount or 0.0))
        tx_date = transaction.transaction_date if transaction else None

        matches: list[dict[str, Any]] = []
        inv_refs_norm = {normalize_digits(r).lower() for r in signals["invoice_refs"]}

        for inv in invoices:
            inv_num_norm = normalize_digits(inv.invoice_number).lower()
            ref_matched = inv_num_norm in inv_refs_norm

            # If party is known and this invoice isn't referenced explicitly by number, prefer same party
            if best_party and not ref_matched and inv.party_id and str(inv.party_id) != best_party["id"]:
                continue

            inv_total = float(inv.total_amount)
            remaining = inv.remaining_amount

            if target_amount <= 0 and not ref_matched:
                continue

            score = 0.0
            match_type = "fuzzy"
            if ref_matched:
                score = 95.0
                match_type = "exact"
                if abs(target_amount - remaining) < 1.0:
                    score = 100.0
            elif abs(target_amount - remaining) < 1.0:
                score = 90.0
                match_type = "exact"
            elif abs(target_amount - inv_total) < 1.0:
                score = 85.0
                match_type = "exact"
            elif remaining > 0 and target_amount < remaining and target_amount > 0 and best_party:
                # Partial payment candidate for the identified party
                score = 72.0
                match_type = "partial"
            elif remaining > 0 and abs(target_amount - remaining) / remaining < 0.05:
                score = 75.0
                match_type = "fuzzy"
            else:
                continue

            if tx_date:
                days_diff = (tx_date - inv.issue_date).days
                if 0 <= days_diff <= 30:
                    score = min(score + 5.0, 100.0)
                elif days_diff < -7 or days_diff > 180:
                    score = max(score - 15.0, 0.0)

            matches.append({
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "amount": inv_total,
                "remaining": remaining,
                "issue_date": inv.issue_date,
                "type": match_type,
                "score": score,
                "party_id": str(inv.party_id) if inv.party_id else None,
                "contract_id": str(inv.contract_id) if inv.contract_id else None,
                "ref_matched": ref_matched,
            })

        matches.sort(key=lambda x: x["score"], reverse=True)
        return matches

    async def _resolve_contract_id(
        self,
        case: FinancialCase,
        best_invoice: Optional[dict[str, Any]],
        signals: dict[str, Any],
        party: Optional[Party],
    ) -> Optional[uuid.UUID]:
        if best_invoice and best_invoice.get("contract_id"):
            return uuid.UUID(best_invoice["contract_id"])
        if signals["contract_refs"]:
            q = select(Contract).where(Contract.contract_number.in_(signals["contract_refs"]))
            if case.company_id:
                q = q.where(Contract.company_id == case.company_id)
            c = (await self.db.execute(q)).scalar_one_or_none()
            if c:
                return c.id
        if party:
            q = select(Contract).where(Contract.party_id == party.id, Contract.status == "active")
            c = (await self.db.execute(q)).scalar_one_or_none()
            if c:
                return c.id
        return None

    def _compute_factors(
        self,
        case: FinancialCase,
        transaction: Optional[BankTransaction],
        evidence_items: list[Evidence],
        signals: dict[str, Any],
        best_party: Optional[dict[str, Any]],
        best_invoice: Optional[dict[str, Any]],
        invoice_matches: Optional[list[dict[str, Any]]] = None,
    ) -> tuple[list[ConfidenceFactor], bool]:
        """Evaluate every evidence factor honestly; returns (factors, currency_ambiguous)."""
        details: dict[str, str] = {}
        tx_amount = abs(float(transaction.amount)) if transaction else abs(float(case.amount or 0.0))

        # 1. Amount match (supports single invoice, batch multi-invoice sum, or evidence amount)
        amount_match: Optional[bool] = False
        currency_ambiguous = False
        ref_matched_list = [m for m in (invoice_matches or []) if m.get("ref_matched")]
        batch_remaining_sum = sum(float(m["remaining"]) for m in ref_matched_list)

        if len(ref_matched_list) >= 2 and tx_amount > 0 and abs(tx_amount - batch_remaining_sum) < 1.0:
            amount_match = True
            nums = "، ".join(f"#{m['invoice_number']}" for m in ref_matched_list)
            details["amount_match"] = f"مبلغ دقیقاً برابر با مجموع فاکتورهای {nums} است ({tx_amount:,.0f} ریال)"
        elif best_invoice and tx_amount > 0:
            rem = float(best_invoice["remaining"])
            if abs(tx_amount - rem) < 1.0:
                amount_match = True
                details["amount_match"] = f"مبلغ دقیقاً با فاکتور برابر است: {tx_amount:,.0f} ریال"
            elif tx_amount < rem and best_invoice["type"] == "partial":
                amount_match = True
                details["amount_match"] = f"پرداخت جزئی معتبر برای فاکتور #{best_invoice['invoice_number']}: {tx_amount:,.0f} از {rem:,.0f}"
            elif rem > 0 and abs(tx_amount - rem) / rem < 0.05:
                amount_match = False
                details["amount_match"] = f"مبلغ نزدیک اما دارای اختلاف: {tx_amount:,.0f} ≠ {rem:,.0f}"
            else:
                amount_match = False
                details["amount_match"] = f"مبلغ با فاکتور مطابقت ندارد: {tx_amount:,.0f} ≠ {rem:,.0f}"
        elif signals["candidate_amounts"] and tx_amount > 0:
            if any(abs(a - tx_amount) < 1.0 for a in signals["candidate_amounts"]):
                amount_match = True
                details["amount_match"] = f"مبلغ تراکنش با مدرک هم‌خوانی دارد: {tx_amount:,.0f} ریال"
            else:
                amount_match = False
                details["amount_match"] = "مبلغ تراکنش با مبلغ استخراج‌شده از مدرک هم‌خوانی ندارد"
        else:
            details["amount_match"] = "سند یا مدرکی برای مقایسه مبلغ وجود ندارد"

        if signals["currency_ambiguous"] and not amount_match:
            currency_ambiguous = True

        # 2. Party match
        party_match = best_party is not None
        if best_party:
            details["party_match"] = f"طرف حساب مشخص شد: {best_party['name']}"
        else:
            details["party_match"] = "طرف حساب به طور قطعی شناسایی نشد"

        # 3. Invoice match
        invoice_match = best_invoice is not None
        if best_invoice:
            prefix = "شماره فاکتور مستقیماً در مدرک یافت شد" if best_invoice.get("ref_matched") else "فاکتور منطبق پیدا شد"
            details["invoice_match"] = f"{prefix}: #{best_invoice['invoice_number']}"
        else:
            details["invoice_match"] = "شماره فاکتور منطبق پیدا نشد"

        # 4. Date match (real check!)
        date_match: Optional[bool] = None
        if transaction and best_invoice:
            days_diff = (transaction.transaction_date - best_invoice["issue_date"]).days
            if -7 <= days_diff <= 90:
                date_match = True
                details["date_match"] = f"تاریخ منطقی است (فاصله {days_diff} روز از صدور فاکتور)"
            else:
                date_match = False
                details["date_match"] = f"فاصله تاریخی غیرمعمول با صدور فاکتور ({days_diff} روز)"
        elif transaction and evidence_items:
            ev_date = evidence_items[0].created_at.date()
            days_diff = abs((transaction.transaction_date - ev_date).days)
            date_match = days_diff <= 14
            details["date_match"] = "تاریخ مدرک و تراکنش هم‌خوان است" if date_match else "اختلاف زمانی زیاد بین مدرک و تراکنش"
        else:
            details["date_match"] = "تاریخ قابل راستی‌آزمایی نیست"

        # 5. Evidence quality (Evidence-first rule: bank-only guessing never reaches 100%)
        has_authorized_evidence = len(evidence_items) > 0
        evidence_quality = has_authorized_evidence and (best_invoice is not None or best_party is not None)
        if has_authorized_evidence:
            details["evidence_quality"] = f"{len(evidence_items)} مدرک معتبر از کانال مجاز ضمیمه شده است"
        else:
            details["evidence_quality"] = "هیچ مدرک پشتیبانی (پیام/رسید/فاکتور) ثبت نشده است"

        # 6. Reference / Tracking number match (evaluated when tracking refs exist)
        reference_match: Optional[bool] = None
        if transaction and transaction.reference_number and signals["tracking_refs"]:
            tx_ref = normalize_digits(transaction.reference_number)
            if tx_ref in [normalize_digits(r) for r in signals["tracking_refs"]]:
                reference_match = True
                details["reference_match"] = f"شماره پیگیری بانکی ({tx_ref}) با مدرک مطابقت دارد"
            else:
                reference_match = False
                details["reference_match"] = "شماره پیگیری بانکی با شماره ذکرشده در مدرک یکسان نیست"

        factors = build_standard_factors(
            amount_match=amount_match,
            reference_match=reference_match,
            party_match=party_match,
            date_match=date_match,
            invoice_match=invoice_match,
            evidence_quality=evidence_quality,
            details=details,
        )
        return factors, currency_ambiguous

    def _build_interpretation(
        self,
        case: FinancialCase,
        transaction: Optional[BankTransaction],
        evidence_items: list[Evidence],
        best_party: Optional[dict[str, Any]],
        best_invoice: Optional[dict[str, Any]],
        result,
    ) -> str:
        parts = []
        direction = "ورودی" if case.direction == "inbound" else "خروجی"
        amt = float(transaction.amount) if transaction else float(case.amount or 0)
        parts.append(f"رویداد مالی {direction}: {amt:,.0f} ریال")
        if evidence_items:
            parts.append(f"تعداد شواهد مجاز: {len(evidence_items)}")
        if best_party:
            parts.append(f"طرف حساب: {best_party['name']}")
        if best_invoice:
            parts.append(f"فاکتور: #{best_invoice['invoice_number']} (مانده {float(best_invoice['remaining']):,.0f} ریال)")
        parts.append(f"میزان اطمینان: {result.score:.1f}%")
        if result.warnings:
            parts.append("هشدارها: " + "؛ ".join(result.warnings))
        return "\n".join(parts)

    async def _save_match(
        self,
        case: FinancialCase,
        match_type: str,
        target_entity_type: str,
        matched_id: str,
        score: float,
        details: dict[str, Any],
        evidence_id: Optional[uuid.UUID] = None,
    ) -> None:
        match = MatchResult(
            company_id=case.company_id,
            financial_case_id=case.id,
            evidence_id=evidence_id,
            match_type=match_type,
            target_entity_type=target_entity_type,
            target_entity_id=matched_id,
            confidence_score=score,
            match_details=details,
            is_confirmed=score >= 85.0,
        )
        self.db.add(match)
