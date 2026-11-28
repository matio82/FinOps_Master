"""End-to-end integration tests with JWT auth, RBAC, tenant isolation, and batch settlement."""

import pytest
from httpx import AsyncClient

from tests.conftest import register_company_admin


@pytest.mark.asyncio
async def test_customer_receipt_evidence_first_flow(client: AsyncClient):
    """Roadmap Section 3: Telegram message + Invoice #1254 + Contract + Bank Credit -> Auto-settle & Graph."""
    cid, token = await register_company_admin(client, "هوشمند مالی پارس", "admin@pars.ir")
    headers = {"Authorization": f"Bearer {token}"}

    ba = (
        await client.post(
            "/api/v1/org/bank-accounts",
            headers=headers,
            json={
                "company_id": cid,
                "bank_name": "ملت",
                "account_number": "1234567890",
                "api_config": {"api_key": "super-secret-bank-token"},
            },
        )
    ).json()
    assert "api_config" not in ba  # Encrypted secrets never leak in API response

    await client.post(
        "/api/v1/org/finance-accounts",
        headers=headers,
        json={
            "company_id": cid,
            "channel_type": "telegram",
            "account_identifier": "pars_finance_bot",
            "display_name": "حساب مالی پارس",
            "is_authorized": True,
        },
    )

    party = (
        await client.post(
            "/api/v1/parties",
            headers=headers,
            json={"company_id": cid, "name": "شرکت آلفا", "type": "customer", "phone": "09121112233"},
        )
    ).json()

    contract = (
        await client.post(
            "/api/v1/parties/contracts",
            headers=headers,
            json={"company_id": cid, "contract_number": "2026-41", "party_id": party["id"], "title": "قرارداد پشتیبانی"},
        )
    ).json()

    inv = (
        await client.post(
            "/api/v1/invoices",
            headers=headers,
            json={
                "company_id": cid,
                "invoice_number": "1254",
                "invoice_type": "sales",
                "party_id": party["id"],
                "contract_id": contract["id"],
                "issue_date": "2026-11-20",
                "total_amount": 5_000_000_000,
            },
        )
    ).json()

    # Telegram intake (public webhook endpoint authorized by FinanceAccount)
    tg_resp = await client.post(
        "/webhooks/telegram/pars_finance_bot",
        json={
            "update_id": 1001,
            "message": {
                "message_id": 55,
                "from": {"id": 99, "first_name": "سارا", "last_name": "احمدی"},
                "chat": {"id": 99},
                "text": "۵۰۰ میلیون تومان بابت فاکتور شماره ۱۲۵۴ توسط شرکت آلفا پرداخت شد. شماره پیگیری 998877",
            },
        },
    )
    assert tg_resp.status_code == 200
    assert tg_resp.json()["ok"] is True

    tx_resp = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "company_id": cid,
            "bank_account_id": ba["id"],
            "amount": 5_000_000_000,
            "transaction_type": "credit",
            "description": "واریز شبا",
            "reference_number": "998877",
            "counterparty_name": "شرکت آلفا",
            "transaction_date": "2026-11-28",
            "auto_match": True,
        },
    )
    assert tx_resp.status_code == 201

    cases = (await client.get(f"/api/v1/cases?company_id={cid}", headers=headers)).json()
    assert cases["total"] == 1
    case_id = cases["items"][0]["id"]

    detail = (await client.get(f"/api/v1/cases/{case_id}", headers=headers)).json()
    assert detail["status"] == "fully_settled"
    assert detail["confidence_score"] >= 85.0
    assert detail["matched_invoice_id"] == inv["id"]
    assert detail["matched_contract_id"] == contract["id"]
    assert len(detail["evidence_items"]) == 1
    assert len(detail["accounting_entries"]) == 1
    assert len(detail["settlement_allocations"]) == 1
    assert len(detail["audit_logs"]) >= 2

    graph = detail["evidence_graph"]
    node_types = {n["type"] for n in graph["nodes"]}
    assert {"financial_case", "invoice", "contract", "bank_transaction", "accounting_entry", "settlement"}.issubset(
        node_types
    )

    inv_after = (await client.get(f"/api/v1/invoices/{inv['id']}", headers=headers)).json()
    assert inv_after["status"] == "paid"
    assert inv_after["remaining_amount"] == 0.0

    # Check P&L and Party Balances
    balances = (await client.get("/api/v1/dashboard/balances", headers=headers)).json()
    assert balances["customers"][0]["total_paid"] == 5_000_000_000.0
    pnl = (await client.get("/api/v1/dashboard/pnl", headers=headers)).json()
    assert pnl["sales_revenue"] == 5_000_000_000.0


@pytest.mark.asyncio
async def test_employee_expense_first_then_bank_debit_links(client: AsyncClient):
    """Roadmap Section 4 & 5: Employee submits receipt first -> Pending Case -> Bank debit links automatically."""
    cid, token = await register_company_admin(client, "پویا تجارت", "admin@pouya.ir")
    headers = {"Authorization": f"Bearer {token}"}

    await client.post("/api/v1/org/branches", headers=headers, json={"company_id": cid, "name": "شعبه تهران"})
    cc = (
        await client.post("/api/v1/org/cost-centers", headers=headers, json={"company_id": cid, "name": "اداری و عمومی"})
    ).json()
    ba = (
        await client.post(
            "/api/v1/org/bank-accounts",
            headers=headers,
            json={"company_id": cid, "bank_name": "سامان", "account_number": "99887766"},
        )
    ).json()

    # Employee user created by admin
    await client.post(
        "/api/v1/auth/users",
        headers=headers,
        json={"name": "علی رضایی", "email": "ali@pouya.ir", "password": "EmpPass123!", "role": "employee"},
    )
    emp_login = await client.post("/api/v1/auth/login", json={"email": "ali@pouya.ir", "password": "EmpPass123!"})
    emp_headers = {"Authorization": f"Bearer {emp_login.json()['access_token']}"}

    ev_resp = await client.post(
        "/api/v1/evidence/upload",
        headers=emp_headers,
        data={
            "company_id": cid,
            "evidence_type": "receipt",
            "source": "telegram",
            "title": "رسید لوازم اداری",
            "description": "برای شعبه تهران، خرید لوازم اداری به مبلغ ۲۵ میلیون تومان از فروشگاه پارسیان",
            "create_expense_case": "true",
            "cost_center_id": cc["id"],
        },
        files={"file": ("receipt.txt", "فروشگاه پارسیان - لوازم اداری - مبلغ 250000000 ریال".encode("utf-8"), "text/plain")},
    )
    assert ev_resp.status_code == 201
    case_id = ev_resp.json()["financial_case_id"]
    assert case_id is not None

    # Employee CANNOT approve their own case (RBAC check!)
    forbidden_approve = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=emp_headers,
        json={"target_status": "confirmed"},
    )
    assert forbidden_approve.status_code == 403

    # Outbound bank transaction links to existing employee expense case
    tx_resp = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "company_id": cid,
            "bank_account_id": ba["id"],
            "amount": 250_000_000,
            "transaction_type": "debit",
            "description": "کارت به کارت خرید ملزومات",
            "transaction_date": "2026-11-28",
            "auto_match": True,
        },
    )
    assert tx_resp.status_code == 201

    all_cases = (await client.get(f"/api/v1/cases?company_id={cid}", headers=headers)).json()
    assert all_cases["total"] == 1
    case_after = (await client.get(f"/api/v1/cases/{case_id}", headers=headers)).json()
    assert case_after["bank_transaction_id"] == tx_resp.json()["id"]


@pytest.mark.asyncio
async def test_batch_settlement_one_tx_two_invoices_and_tenant_isolation(client: AsyncClient):
    """Test 1 transaction paying 2 invoices (batch settlement) AND strict cross-company 403 isolation."""
    cid1, tok1 = await register_company_admin(client, "شرکت اول", "a@one.ir")
    cid2, tok2 = await register_company_admin(client, "شرکت دوم", "b@two.ir")
    h1 = {"Authorization": f"Bearer {tok1}"}
    h2 = {"Authorization": f"Bearer {tok2}"}

    # Unauthenticated request rejected
    assert (await client.get("/api/v1/cases")).status_code == 401
    # Cross-tenant request rejected
    assert (await client.get(f"/api/v1/cases?company_id={cid1}", headers=h2)).status_code == 403

    ba1 = (
        await client.post(
            "/api/v1/org/bank-accounts",
            headers=h1,
            json={"company_id": cid1, "bank_name": "ملی", "account_number": "101010"},
        )
    ).json()
    party1 = (
        await client.post(
            "/api/v1/parties",
            headers=h1,
            json={"company_id": cid1, "name": "نگین صنعت", "type": "customer"},
        )
    ).json()

    inv1 = (
        await client.post(
            "/api/v1/invoices",
            headers=h1,
            json={
                "company_id": cid1,
                "invoice_number": "101",
                "invoice_type": "sales",
                "party_id": party1["id"],
                "issue_date": "2026-11-20",
                "total_amount": 500_000_000,
            },
        )
    ).json()
    inv2 = (
        await client.post(
            "/api/v1/invoices",
            headers=h1,
            json={
                "company_id": cid1,
                "invoice_number": "102",
                "invoice_type": "sales",
                "party_id": party1["id"],
                "issue_date": "2026-11-22",
                "total_amount": 500_000_000,
            },
        )
    ).json()

    # Manual batch allocation of 1,000,000,000 IRR across two 500M invoices
    case = (
        await client.post(
            "/api/v1/cases",
            headers=h1,
            json={"company_id": cid1, "direction": "inbound", "amount": 1_000_000_000, "description": "واریز تجمیعی"},
        )
    ).json()

    # Allocate first 500M -> Case should become partially_settled (NOT fully_settled!)
    await client.post(
        f"/api/v1/cases/{case['id']}/allocations",
        headers=h1,
        json={"invoice_id": inv1["id"], "allocated_amount": 500_000_000},
    )
    mid_case = (await client.get(f"/api/v1/cases/{case['id']}", headers=h1)).json()
    assert mid_case["status"] == "partially_settled"

    # Allocate second 500M -> Case now becomes fully_settled
    await client.post(
        f"/api/v1/cases/{case['id']}/allocations",
        headers=h1,
        json={"invoice_id": inv2["id"], "allocated_amount": 500_000_000},
    )
    end_case = (await client.get(f"/api/v1/cases/{case['id']}", headers=h1)).json()
    assert end_case["status"] == "fully_settled"
    assert len(end_case["settlement_allocations"]) == 2

    # Also test auto batch matching via message mentioning "فاکتورهای 103 و 104"
    inv3 = (
        await client.post(
            "/api/v1/invoices",
            headers=h1,
            json={
                "company_id": cid1,
                "invoice_number": "103",
                "invoice_type": "sales",
                "party_id": party1["id"],
                "issue_date": "2026-11-24",
                "total_amount": 300_000_000,
            },
        )
    ).json()
    inv4 = (
        await client.post(
            "/api/v1/invoices",
            headers=h1,
            json={
                "company_id": cid1,
                "invoice_number": "104",
                "invoice_type": "sales",
                "party_id": party1["id"],
                "issue_date": "2026-11-25",
                "total_amount": 200_000_000,
            },
        )
    ).json()

    await client.post(
        "/api/v1/evidence",
        headers=h1,
        json={
            "company_id": cid1,
            "evidence_type": "message",
            "source": "telegram",
            "description": "۵۰ میلیون تومان بابت فاکتورهای 103 و 104 توسط نگین صنعت واریز شد",
        },
    )
    await client.post(
        "/api/v1/transactions",
        headers=h1,
        json={
            "company_id": cid1,
            "bank_account_id": ba1["id"],
            "amount": 500_000_000,
            "transaction_type": "credit",
            "counterparty_name": "نگین صنعت",
            "transaction_date": "2026-11-28",
            "auto_match": True,
        },
    )
    assert (await client.get(f"/api/v1/invoices/{inv3['id']}", headers=h1)).json()["status"] == "paid"
    assert (await client.get(f"/api/v1/invoices/{inv4['id']}", headers=h1)).json()["status"] == "paid"
    # Tenant 2 cannot see Tenant 1's cases
    assert (await client.get("/api/v1/cases", headers=h2)).json()["total"] == 0


@pytest.mark.asyncio
async def test_exceptions_csv_import_and_erp_export(client: AsyncClient):
    """Test over-limit/no-evidence exceptions, CSV bank import, NL Q&A, and Sepidar/Excel export."""
    cid, token = await register_company_admin(client, "صنعت نوین", "admin@novin.ir")
    headers = {"Authorization": f"Bearer {token}"}

    ba = (
        await client.post(
            "/api/v1/org/bank-accounts",
            headers=headers,
            json={"company_id": cid, "bank_name": "ملی", "account_number": "445566"},
        )
    ).json()

    # Over default 500M limit with no evidence
    await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "company_id": cid,
            "bank_account_id": ba["id"],
            "amount": 850_000_000,
            "transaction_type": "debit",
            "description": "برداشت نامشخص",
            "transaction_date": "2026-11-28",
            "auto_match": True,
        },
    )

    excs = (await client.get(f"/api/v1/exceptions?company_id={cid}", headers=headers)).json()
    exc_types = {e["exception_type"] for e in excs["items"]}
    assert "no_evidence" in exc_types
    assert "over_limit" in exc_types

    csv_bytes = "تاریخ,بستانکار,بدهکار,شرح,شماره پیگیری\n1405/09/05,120000000,0,واریز آزمایشی,REF777\n".encode("utf-8")
    imp = await client.post(
        "/api/v1/transactions/import-csv",
        headers=headers,
        data={"bank_account_id": ba["id"], "company_id": cid, "auto_match": "false"},
        files={"file": ("statement.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 1

    ask = (
        await client.post(
            "/api/v1/dashboard/ask",
            headers=headers,
            json={"company_id": cid, "question": "چرا نقدینگی منفی شده است؟"},
        )
    ).json()
    assert "850,000,000" in ask["answer"]

    entry = (
        await client.post(
            "/api/v1/accounting/entries",
            headers=headers,
            json={
                "company_id": cid,
                "debit_account": "6190 - سایر هزینه‌ها",
                "credit_account": "1110 - بانک",
                "amount": 50_000_000,
                "entry_date": "2026-11-28T10:00:00",
            },
        )
    ).json()
    post_res = await client.post(f"/api/v1/accounting/entries/{entry['id']}/post?erp_system=sepidar", headers=headers)
    assert post_res.status_code == 200
    assert post_res.json()["posted_to_erp"] is True

    csv_export = await client.get(f"/api/v1/accounting/export/excel?company_id={cid}", headers=headers)
    assert csv_export.status_code == 200
    assert "6190" in csv_export.text


@pytest.mark.asyncio
async def test_idempotency_hash_ocr_edit_reopen_sync_job_and_masking(client: AsyncClient):
    """Verify SHA-256 dedupe, OCR manual edit preserving raw text, case reopen, SyncJob idempotency, masking, and column mapping."""
    cid, token = await register_company_admin(client, "تضمین کیفیت", "qa@finops.ir")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Policy update + audit log
    pol = await client.patch(
        "/api/v1/org/company",
        headers=headers,
        json={"auto_confirm_threshold": 88.0, "expense_approval_limit": 400_000_000},
    )
    assert pol.status_code == 200
    assert pol.json()["auto_confirm_threshold"] == 88.0

    # 2. Masked card/iban on bank accounts and transactions
    ba = (
        await client.post(
            "/api/v1/org/bank-accounts",
            headers=headers,
            json={
                "company_id": cid,
                "bank_name": "پاسارگاد",
                "account_number": "20203030",
                "card_number": "5022291012345678",
                "iban": "IR110570020203030123456789",
            },
        )
    ).json()
    assert ba["card_number"] == "5022********5678"
    assert ba["iban"].startswith("IR11") and "****" in ba["iban"]

    # 3. Duplicate file upload SHA-256 deduplication
    file_bytes = "رسید خرید ملزومات مبلغ ۱۲۰۰۰۰۰۰۰ ریال".encode("utf-8")
    up1 = await client.post(
        "/api/v1/evidence/upload",
        headers=headers,
        data={"evidence_type": "receipt", "source": "upload", "create_expense_case": "false"},
        files={"file": ("dup.txt", file_bytes, "text/plain")},
    )
    up2 = await client.post(
        "/api/v1/evidence/upload",
        headers=headers,
        data={"evidence_type": "receipt", "source": "upload", "create_expense_case": "false"},
        files={"file": ("dup_copy.txt", file_bytes, "text/plain")},
    )
    assert up1.status_code == 201 and up2.status_code == 201
    assert up1.json()["id"] == up2.json()["id"]
    ev_id = up1.json()["id"]
    raw_ocr = up1.json()["ocr_text"]

    # 4. Manual OCR correction preserves raw ocr_text and records audit log
    corr = await client.patch(
        f"/api/v1/evidence/{ev_id}",
        headers=headers,
        json={"normalized_amount_irr": 125_000_000, "is_verified": True, "correction_note": "اصلاح عدد OCR"},
    )
    assert corr.status_code == 200
    assert corr.json()["normalized_amount_irr"] == 125_000_000.0
    assert corr.json()["ocr_text"] == raw_ocr

    # 5. CSV column mapping + masked counterparty account + notification generation
    csv_mapped = "DateCol,InCol,OutCol,RefCol,NoteCol\n2026-11-28,700000000,0,MAP-101,واریز آزمایشی\n".encode("utf-8")
    imp = await client.post(
        "/api/v1/transactions/import-csv",
        headers=headers,
        data={
            "bank_account_id": ba["id"],
            "auto_match": "true",
            "column_mapping": '{"date":"DateCol","credit":"InCol","debit":"OutCol","reference":"RefCol","description":"NoteCol"}',
        },
        files={"file": ("mapped.csv", csv_mapped, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 1
    mapped_case_id = imp.json()["items"][0]["case_id"]

    notifs = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert notifs["unread_count"] >= 1

    # 6. Confirm, Reopen closed case with mandatory reason, and verify AuditLog
    c_resp = await client.post(
        f"/api/v1/cases/{mapped_case_id}/transition",
        headers=headers,
        json={"target_status": "confirmed", "create_accounting_entry": True},
    )
    assert c_resp.status_code == 200
    r_resp = await client.post(
        f"/api/v1/cases/{mapped_case_id}/transition",
        headers=headers,
        json={"target_status": "fully_settled", "notes": "بستن آزمایشی پرونده"},
    )
    assert r_resp.status_code == 200
    reopen = await client.post(
        f"/api/v1/cases/{mapped_case_id}/reopen",
        headers=headers,
        json={"reason": "ارائه مدرک جدید توسط مشتری"},
    )
    assert reopen.status_code == 200
    assert reopen.json()["status"] == "needs_review"

    # 7. Idempotent ERP SyncJob (preview + post + retry must NOT duplicate)
    entries = (await client.get("/api/v1/accounting/entries", headers=headers)).json()
    entry_id = entries[0]["id"]
    prev = await client.get(f"/api/v1/accounting/entries/{entry_id}/preview?erp_system=holoo", headers=headers)
    assert prev.status_code == 200
    assert prev.json()["erp_system"] == "holoo"

    p1 = await client.post(f"/api/v1/accounting/entries/{entry_id}/post?erp_system=holoo", headers=headers)
    p2 = await client.post(f"/api/v1/accounting/entries/{entry_id}/post?erp_system=holoo", headers=headers)
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["erp_reference"] == p2.json()["erp_reference"]

    jobs = (await client.get("/api/v1/accounting/sync-jobs", headers=headers)).json()
    assert len(jobs) == 1
    retry = await client.post(f"/api/v1/accounting/sync-jobs/{jobs[0]['id']}/retry", headers=headers)
    assert retry.status_code == 200
    assert len((await client.get("/api/v1/accounting/sync-jobs", headers=headers)).json()) == 1

    audits = (await client.get("/api/v1/org/audit-logs", headers=headers)).json()
    actions = {a["action"] for a in audits}
    assert {"policy_updated", "evidence_corrected", "case_reopened"}.issubset(actions)
