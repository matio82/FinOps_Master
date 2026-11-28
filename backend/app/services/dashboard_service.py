"""Dashboard service - KPIs, Party Balances, Profit & Loss, Period Comparisons, and AI Q&A."""

import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.engine import ai_engine
from app.core.enums import CaseOriginType, CaseStatus, ExceptionStatus, InvoiceType
from app.models.company import CostCenter
from app.models.exception import FinancialException
from app.models.financial_case import FinancialCase
from app.models.invoice import Invoice
from app.models.party import Party
from app.models.transaction import BankTransaction


class DashboardService:
    """Computes live KPIs, Party AR/AP balances, P&L, cash flows, and period-aware NL Q&A."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_dashboard(self, company_id: Optional[uuid.UUID] = None) -> dict[str, Any]:
        case_q = select(FinancialCase)
        tx_q = select(BankTransaction)
        inv_q = select(Invoice)
        exc_q = select(FinancialException)

        if company_id:
            case_q = case_q.where(FinancialCase.company_id == company_id)
            tx_q = tx_q.where(BankTransaction.company_id == company_id)
            inv_q = inv_q.where(Invoice.company_id == company_id)
            exc_q = exc_q.where(FinancialException.company_id == company_id)

        cases = list((await self.db.execute(case_q.order_by(FinancialCase.created_at.desc()))).scalars().all())
        txs = list((await self.db.execute(tx_q.order_by(BankTransaction.transaction_date.asc()))).scalars().all())
        invoices = list((await self.db.execute(inv_q)).scalars().all())
        exceptions = list(
            (await self.db.execute(exc_q.order_by(FinancialException.created_at.desc()))).scalars().all()
        )

        total_cases = len(cases)
        confirmed_statuses = {CaseStatus.CONFIRMED.value, CaseStatus.PARTIALLY_SETTLED.value, CaseStatus.FULLY_SETTLED.value}
        review_statuses = {CaseStatus.NEEDS_REVIEW.value, CaseStatus.PENDING_APPROVAL.value, CaseStatus.MISMATCH.value}

        confirmed_cases = sum(1 for c in cases if c.status in confirmed_statuses)
        needs_review = sum(1 for c in cases if c.status in review_statuses)
        open_cases = sum(1 for c in cases if c.status not in {CaseStatus.FULLY_SETTLED.value, CaseStatus.REJECTED.value})
        open_exceptions = [e for e in exceptions if e.status in {ExceptionStatus.OPEN.value, ExceptionStatus.IN_PROGRESS.value}]

        total_inflow = sum(float(t.amount) for t in txs if t.transaction_type == "credit")
        total_outflow = sum(float(t.amount) for t in txs if t.transaction_type == "debit")
        cash_position = total_inflow - total_outflow

        accounts_receivable = sum(
            inv.remaining_amount
            for inv in invoices
            if inv.invoice_type == InvoiceType.SALES.value and inv.status not in ("paid", "cancelled")
        )
        accounts_payable = sum(
            inv.remaining_amount
            for inv in invoices
            if inv.invoice_type == InvoiceType.PURCHASE.value and inv.status not in ("paid", "cancelled")
        )
        outstanding_invoices_count = sum(
            1 for inv in invoices if inv.status not in ("paid", "cancelled") and inv.remaining_amount > 0
        )

        unmatched_transactions = sum(
            1 for c in cases if c.bank_transaction_id is not None and c.matched_invoice_id is None and c.matched_party_id is None
        )
        pending_payments_amount = sum(
            float(c.amount or 0.0)
            for c in cases
            if c.origin_type == CaseOriginType.EMPLOYEE_EXPENSE.value and c.bank_transaction_id is None and c.status != CaseStatus.REJECTED.value
        )
        employee_expenses_amount = sum(
            float(c.amount or 0.0) for c in cases if c.origin_type == CaseOriginType.EMPLOYEE_EXPENSE.value
        )

        daily: dict[str, dict[str, float]] = defaultdict(lambda: {"inflow": 0.0, "outflow": 0.0})
        for t in txs:
            key = t.transaction_date.isoformat()
            if t.transaction_type == "credit":
                daily[key]["inflow"] += float(t.amount)
            else:
                daily[key]["outflow"] += float(t.amount)

        running = 0.0
        cash_flow = []
        for day in sorted(daily.keys()):
            inflow = daily[day]["inflow"]
            outflow = daily[day]["outflow"]
            running += inflow - outflow
            cash_flow.append({"date": day, "inflow": inflow, "outflow": outflow, "balance": running})

        cc_totals: dict[str, float] = defaultdict(float)
        cc_names: dict[uuid.UUID, str] = {}
        cc_q = select(CostCenter)
        if company_id:
            cc_q = cc_q.where(CostCenter.company_id == company_id)
        for cc in (await self.db.execute(cc_q)).scalars().all():
            cc_names[cc.id] = cc.name

        for c in cases:
            if c.direction == "outbound" and c.amount:
                label = cc_names.get(c.cost_center_id, c.expense_category or "عمومی") if c.cost_center_id else (c.expense_category or "عمومی")
                cc_totals[label] += float(c.amount)

        cost_center_breakdown = [
            {"name": k, "amount": v} for k, v in sorted(cc_totals.items(), key=lambda x: x[1], reverse=True)
        ]

        return {
            "summary": {
                "total_cases": total_cases,
                "open_cases": open_cases,
                "confirmed_cases": confirmed_cases,
                "needs_review": needs_review,
                "exceptions": len(open_exceptions),
                "total_inflow": total_inflow,
                "total_outflow": total_outflow,
                "cash_position": cash_position,
                "accounts_receivable": accounts_receivable,
                "accounts_payable": accounts_payable,
                "unmatched_transactions": unmatched_transactions,
                "outstanding_invoices_count": outstanding_invoices_count,
                "pending_payments_amount": pending_payments_amount,
                "employee_expenses_amount": employee_expenses_amount,
            },
            "cash_flow": cash_flow,
            "recent_cases": [
                {
                    "id": str(c.id),
                    "case_number": c.case_number,
                    "status": c.status,
                    "direction": c.direction,
                    "amount": float(c.amount) if c.amount is not None else None,
                    "confidence_score": c.confidence_score,
                    "description": c.description,
                    "created_at": c.created_at.isoformat(),
                }
                for c in cases[:10]
            ],
            "recent_exceptions": [
                {
                    "id": str(e.id),
                    "financial_case_id": str(e.financial_case_id) if e.financial_case_id else None,
                    "exception_type": e.exception_type,
                    "severity": e.severity,
                    "description": e.description,
                    "status": e.status,
                    "created_at": e.created_at.isoformat(),
                }
                for e in open_exceptions[:10]
            ],
            "cost_center_breakdown": cost_center_breakdown,
        }

    async def get_party_balances(self, company_id: Optional[uuid.UUID] = None) -> dict[str, Any]:
        """Compute receivable/payable balances per Customer and Vendor."""
        p_q = select(Party)
        inv_q = select(Invoice).where(Invoice.status != "cancelled")
        if company_id:
            p_q = p_q.where(Party.company_id == company_id)
            inv_q = inv_q.where(Invoice.company_id == company_id)

        parties = {p.id: p for p in (await self.db.execute(p_q)).scalars().all()}
        invoices = (await self.db.execute(inv_q)).scalars().all()

        stats: dict[uuid.UUID, dict[str, Any]] = {}
        for pid, p in parties.items():
            stats[pid] = {
                "party_id": str(pid),
                "name": p.name,
                "type": p.type,
                "total_billed": 0.0,
                "total_paid": 0.0,
                "open_balance": 0.0,
                "open_invoices": 0,
            }

        for inv in invoices:
            if inv.party_id and inv.party_id in stats:
                row = stats[inv.party_id]
                row["total_billed"] += float(inv.total_amount)
                row["total_paid"] += float(inv.paid_amount)
                rem = inv.remaining_amount
                row["open_balance"] += rem
                if rem > 0 and inv.status != "paid":
                    row["open_invoices"] += 1

        customers = sorted(
            [v for v in stats.values() if v["type"] == "customer"],
            key=lambda x: x["open_balance"],
            reverse=True,
        )
        vendors = sorted(
            [v for v in stats.values() if v["type"] == "vendor"],
            key=lambda x: x["open_balance"],
            reverse=True,
        )
        return {"customers": customers, "vendors": vendors}

    async def get_profit_and_loss(self, company_id: Optional[uuid.UUID] = None) -> dict[str, Any]:
        """Compute Revenue, Operating Expenses, Net Profit/Loss, and 30-day period delta."""
        inv_q = select(Invoice).where(Invoice.status != "cancelled")
        case_q = select(FinancialCase).where(FinancialCase.status != CaseStatus.REJECTED.value)
        tx_q = select(BankTransaction)
        if company_id:
            inv_q = inv_q.where(Invoice.company_id == company_id)
            case_q = case_q.where(FinancialCase.company_id == company_id)
            tx_q = tx_q.where(BankTransaction.company_id == company_id)

        invoices = (await self.db.execute(inv_q)).scalars().all()
        cases = (await self.db.execute(case_q)).scalars().all()
        txs = (await self.db.execute(tx_q)).scalars().all()

        sales_revenue = sum(float(i.total_amount) for i in invoices if i.invoice_type == InvoiceType.SALES.value)
        purchase_costs = sum(float(i.total_amount) for i in invoices if i.invoice_type == InvoiceType.PURCHASE.value)

        expense_by_category: dict[str, float] = defaultdict(float)
        direct_expenses = 0.0
        for c in cases:
            if c.direction == "outbound" and c.matched_invoice_id is None and c.amount:
                amt = float(c.amount)
                direct_expenses += amt
                expense_by_category[c.expense_category or "other"] += amt

        total_expenses = purchase_costs + direct_expenses
        net_profit = sales_revenue - total_expenses

        # 30-day cash period comparison
        today = date.today()
        d30 = today - timedelta(days=30)
        d60 = today - timedelta(days=60)
        curr_in = sum(float(t.amount) for t in txs if t.transaction_type == "credit" and t.transaction_date >= d30)
        curr_out = sum(float(t.amount) for t in txs if t.transaction_type == "debit" and t.transaction_date >= d30)
        prev_in = sum(float(t.amount) for t in txs if t.transaction_type == "credit" and d60 <= t.transaction_date < d30)
        prev_out = sum(float(t.amount) for t in txs if t.transaction_type == "debit" and d60 <= t.transaction_date < d30)

        return {
            "sales_revenue": sales_revenue,
            "purchase_costs": purchase_costs,
            "direct_operating_expenses": direct_expenses,
            "total_expenses": total_expenses,
            "net_profit": net_profit,
            "expense_by_category": dict(expense_by_category),
            "period_comparison_30d": {
                "current_inflow": curr_in,
                "current_outflow": curr_out,
                "current_net": curr_in - curr_out,
                "previous_inflow": prev_in,
                "previous_outflow": prev_out,
                "previous_net": prev_in - prev_out,
                "inflow_delta": curr_in - prev_in,
                "outflow_delta": curr_out - prev_out,
            },
        }

    async def ask_question(self, question: str, company_id: Optional[uuid.UUID] = None) -> dict[str, Any]:
        dash = await self.get_dashboard(company_id)
        pnl = await self.get_profit_and_loss(company_id)
        s = dash["summary"]
        p30 = pnl["period_comparison_30d"]

        context = (
            f"مجموع ورودی نقد: {s['total_inflow']:,.0f} ریال\n"
            f"مجموع خروجی نقد: {s['total_outflow']:,.0f} ریال\n"
            f"خالص جریان نقدی: {s['cash_position']:,.0f} ریال\n"
            f"تغییر ۳۰ روز اخیر نسبت به دوره قبل: ورودی {p30['inflow_delta']:+,.0f} ریال، خروجی {p30['outflow_delta']:+,.0f} ریال\n"
            f"درآمد فروش: {pnl['sales_revenue']:,.0f} ریال | کل هزینه‌ها: {pnl['total_expenses']:,.0f} ریال | سود/زیان خالص: {pnl['net_profit']:,.0f} ریال\n"
            f"حساب‌های دریافتنی باز (AR): {s['accounts_receivable']:,.0f} ریال\n"
            f"حساب‌های پرداختنی باز (AP): {s['accounts_payable']:,.0f} ریال\n"
            f"هزینه‌های ثبت‌شده کارمندان: {s['employee_expenses_amount']:,.0f} ریال\n"
            f"تراکنش‌های تطبیق‌نیافته: {s['unmatched_transactions']} مورد | مغایرت‌های باز: {s['exceptions']} مورد\n"
            f"تفکیک هزینه‌ها بر اساس مرکز هزینه/دسته: {dash['cost_center_breakdown']}"
        )

        llm_answer = await ai_engine.answer_question(question, context)
        if llm_answer:
            return {"question": question, "answer": llm_answer, "data_context": {**s, "pnl": pnl}}

        top_cc = dash["cost_center_breakdown"][0] if dash["cost_center_breakdown"] else None
        top_cc_txt = (
            f"بیشترین هزینه مربوط به «{top_cc['name']}» به مبلغ {top_cc['amount']:,.0f} ریال است. "
            if top_cc
            else ""
        )
        answer = (
            f"بر اساس داده‌های واقعی سیستم: مجموع ورودی نقد {s['total_inflow']:,.0f} ریال و خروجی "
            f"{s['total_outflow']:,.0f} ریال است (خالص نقدی: {s['cash_position']:,.0f} ریال). "
            f"تغییر ۳۰ روز اخیر نسبت به ۳۰ روز قبل: ورودی {p30['inflow_delta']:+,.0f} ریال و خروجی {p30['outflow_delta']:+,.0f} ریال. "
            f"درآمد کل {pnl['sales_revenue']:,.0f} ریال، هزینه کل {pnl['total_expenses']:,.0f} ریال و سود/زیان خالص {pnl['net_profit']:+,.0f} ریال است. "
            f"مطالبات دریافتنی {s['accounts_receivable']:,.0f} ریال و بدهی پرداختنی {s['accounts_payable']:,.0f} ریال است. "
            f"{top_cc_txt}"
            f"{s['unmatched_transactions']} تراکنش تطبیق‌نیافته و {s['exceptions']} استثنای باز وجود دارد."
        )
        return {"question": question, "answer": answer, "data_context": {**s, "pnl": pnl}}
