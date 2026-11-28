"""Financial Evidence Graph service - Builds full traceable relationship chains for a Case."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Branch, CostCenter, Project
from app.models.contract import Contract
from app.models.financial_case import FinancialCase
from app.models.invoice import Invoice
from app.models.party import Party
from app.models.user import User


class FinancialGraphService:
    """Constructs a structured node-edge Financial Evidence Graph for any Financial Case."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def build_case_graph(self, case: FinancialCase) -> dict[str, Any]:
        """Build the traceable Evidence Graph for either inbound customer or outbound expense flows."""
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        case_node_id = f"case:{case.id}"
        nodes.append({
            "id": case_node_id,
            "type": "financial_case",
            "label": f"پرونده مالی #{case.case_number}",
            "status": case.status,
            "amount": float(case.amount) if case.amount is not None else None,
            "confidence": case.confidence_score,
        })

        # Party (Customer / Vendor)
        party_node_id = None
        if case.matched_party_id:
            party = (await self.db.execute(select(Party).where(Party.id == case.matched_party_id))).scalar_one_or_none()
            if party:
                party_node_id = f"party:{party.id}"
                nodes.append({
                    "id": party_node_id,
                    "type": f"party_{party.type}",
                    "label": party.name,
                    "party_type": party.type,
                    "phone": party.phone,
                })

        # Contract
        contract_node_id = None
        if case.matched_contract_id:
            contract = (
                await self.db.execute(select(Contract).where(Contract.id == case.matched_contract_id))
            ).scalar_one_or_none()
            if contract:
                contract_node_id = f"contract:{contract.id}"
                nodes.append({
                    "id": contract_node_id,
                    "type": "contract",
                    "label": f"قرارداد #{contract.contract_number}",
                    "title": contract.title,
                })
                if party_node_id:
                    edges.append({"from": party_node_id, "to": contract_node_id, "relation": "signed_contract"})

        # Invoice
        invoice_node_id = None
        if case.matched_invoice_id:
            inv = (
                await self.db.execute(select(Invoice).where(Invoice.id == case.matched_invoice_id))
            ).scalar_one_or_none()
            if inv:
                invoice_node_id = f"invoice:{inv.id}"
                nodes.append({
                    "id": invoice_node_id,
                    "type": "invoice",
                    "label": f"فاکتور #{inv.invoice_number}",
                    "amount": float(inv.total_amount),
                    "paid_amount": float(inv.paid_amount),
                    "status": inv.status,
                })
                if contract_node_id:
                    edges.append({"from": contract_node_id, "to": invoice_node_id, "relation": "covers_invoice"})
                elif party_node_id:
                    edges.append({"from": party_node_id, "to": invoice_node_id, "relation": "billed_to"})

        # Employee submitter (for outbound expense workflows)
        submitter_node_id = None
        if case.submitted_by:
            user = (await self.db.execute(select(User).where(User.id == case.submitted_by))).scalar_one_or_none()
            if user:
                submitter_node_id = f"employee:{user.id}"
                nodes.append({"id": submitter_node_id, "type": "employee", "label": f"کارمند: {user.name}"})

        # Evidence nodes
        ev_node_ids: list[str] = []
        for ev in case.evidence_items:
            ev_id = f"evidence:{ev.id}"
            ev_node_ids.append(ev_id)
            nodes.append({
                "id": ev_id,
                "type": f"evidence_{ev.evidence_type}",
                "label": ev.title or f"{ev.evidence_type} ({ev.source})",
                "source": ev.source,
                "confidence": ev.extraction_confidence,
            })
            if submitter_node_id:
                edges.append({"from": submitter_node_id, "to": ev_id, "relation": "submitted"})
            if invoice_node_id:
                edges.append({"from": invoice_node_id, "to": ev_id, "relation": "referenced_in"})

        # Bank Transaction node
        tx_node_id = None
        if case.bank_transaction:
            tx = case.bank_transaction
            tx_node_id = f"transaction:{tx.id}"
            nodes.append({
                "id": tx_node_id,
                "type": "bank_transaction",
                "label": f"تراکنش بانکی {float(tx.amount):,.0f} ریال",
                "transaction_type": tx.transaction_type,
                "reference_number": tx.reference_number,
                "date": tx.transaction_date.isoformat(),
            })
            for ev_id in ev_node_ids:
                edges.append({"from": ev_id, "to": tx_node_id, "relation": "corroborates"})
            edges.append({"from": tx_node_id, "to": case_node_id, "relation": "anchored_in_case"})
            if party_node_id and not invoice_node_id:
                edges.append({"from": party_node_id, "to": tx_node_id, "relation": "counterparty"})
        else:
            for ev_id in ev_node_ids:
                edges.append({"from": ev_id, "to": case_node_id, "relation": "initiates_case"})

        # Branch / Cost Center / Project
        if case.branch_id:
            br = (await self.db.execute(select(Branch).where(Branch.id == case.branch_id))).scalar_one_or_none()
            if br:
                br_id = f"branch:{br.id}"
                nodes.append({"id": br_id, "type": "branch", "label": br.name})
                edges.append({"from": case_node_id, "to": br_id, "relation": "belongs_to_branch"})

        if case.cost_center_id:
            cc = (
                await self.db.execute(select(CostCenter).where(CostCenter.id == case.cost_center_id))
            ).scalar_one_or_none()
            if cc:
                cc_id = f"cost_center:{cc.id}"
                nodes.append({"id": cc_id, "type": "cost_center", "label": f"مرکز هزینه: {cc.name}"})
                edges.append({"from": case_node_id, "to": cc_id, "relation": "charged_to"})

        if case.project_id:
            pr = (await self.db.execute(select(Project).where(Project.id == case.project_id))).scalar_one_or_none()
            if pr:
                pr_id = f"project:{pr.id}"
                nodes.append({"id": pr_id, "type": "project", "label": f"پروژه: {pr.name}"})
                edges.append({"from": case_node_id, "to": pr_id, "relation": "allocated_to_project"})

        # Accounting Entries & Settlement
        for entry in case.accounting_entries:
            en_id = f"accounting:{entry.id}"
            nodes.append({
                "id": en_id,
                "type": "accounting_entry",
                "label": f"سند {entry.entry_number or ''}: {entry.debit_account} / {entry.credit_account}",
                "is_posted": entry.is_posted,
                "amount": float(entry.amount),
            })
            edges.append({"from": case_node_id, "to": en_id, "relation": "generates_entry"})

        for alloc in case.settlement_allocations:
            st_id = f"settlement:{alloc.id}"
            nodes.append({
                "id": st_id,
                "type": "settlement",
                "label": f"تسویه {float(alloc.allocated_amount):,.0f} ریال",
                "allocation_type": alloc.allocation_type,
            })
            edges.append({"from": case_node_id, "to": st_id, "relation": "settles"})
            if invoice_node_id:
                edges.append({"from": st_id, "to": invoice_node_id, "relation": "reduces_balance"})

        return {
            "case_id": str(case.id),
            "case_number": case.case_number,
            "nodes": nodes,
            "edges": edges,
        }
