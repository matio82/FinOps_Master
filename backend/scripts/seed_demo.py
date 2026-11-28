"""Idempotent demo seed script populating realistic Iranian company financial data."""

import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Ensure backend root is on sys.path and default to local SQLite if not set
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{(BACKEND_DIR / 'hesabdar.db').as_posix()}")
os.environ.setdefault("DEBUG", "false")

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: F401, E402
from app.connectors.accounting import get_erp_adapter  # noqa: E402
from app.core.enums import (  # noqa: E402
    CaseStatus,
    EvidenceSource,
    EvidenceType,
    InvoiceType,
    PartyType,
    UserRole,
)
from app.core.normalization import normalize_persian_name  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.database import async_session, close_db, init_db  # noqa: E402
from app.models.bank_account import BankAccount  # noqa: E402
from app.models.company import Branch, Company, CostCenter, FinanceAccount, Project  # noqa: E402
from app.models.contract import Contract  # noqa: E402
from app.models.invoice import Invoice  # noqa: E402
from app.models.party import Party  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.accounting_service import AccountingService  # noqa: E402
from app.services.case_service import CaseService  # noqa: E402
from app.services.evidence_service import EvidenceService  # noqa: E402
from app.services.transaction_service import TransactionService  # noqa: E402


async def seed() -> None:
    await init_db()

    async with async_session() as db:
        existing_admin = (
            await db.execute(select(User).where(User.email == "admin@pars-finops.ir"))
        ).scalar_one_or_none()
        if existing_admin:
            print("Demo data already exists for admin@pars-finops.ir. Skipping seed.")
            return

        # 1. Company & Organization
        company = Company(
            name="گروه فناوری و تجارت پارس",
            legal_name="شرکت توسعه فناوری و تجارت هوشمند پارس (سهامی خاص)",
            tax_id="14009876543",
            national_id="14009876543",
            default_currency="IRR",
            auto_confirm_threshold=85.0,
            review_threshold=60.0,
            expense_approval_limit=500_000_000.0,
        )
        db.add(company)
        await db.flush()

        # Users
        admin = User(
            company_id=company.id,
            name="مهدی محمدی (مدیر مالی)",
            email="admin@pars-finops.ir",
            phone="09121002030",
            hashed_password=hash_password("Pars@2026!"),
            role=UserRole.ADMIN.value,
        )
        accountant = User(
            company_id=company.id,
            name="سارا احمدی (حسابدار ارشد)",
            email="sara@pars-finops.ir",
            phone="09123004050",
            hashed_password=hash_password("Acc@2026!"),
            role=UserRole.ACCOUNTANT.value,
        )
        employee = User(
            company_id=company.id,
            name="علی رضایی (کارمند عملیات)",
            email="ali@pars-finops.ir",
            phone="09125006070",
            hashed_password=hash_password("Emp@2026!"),
            role=UserRole.EMPLOYEE.value,
        )
        db.add_all([admin, accountant, employee])

        # Branches, Cost Centers, Projects
        branch_tehran = Branch(company_id=company.id, name="شعبه مرکزی تهران", code="BR-THR")
        branch_isfahan = Branch(company_id=company.id, name="شعبه اصفهان", code="BR-ISF")
        db.add_all([branch_tehran, branch_isfahan])
        await db.flush()

        cc_tech = CostCenter(company_id=company.id, branch_id=branch_tehran.id, code="CC-10", name="فنی و زیرساخت")
        cc_admin = CostCenter(company_id=company.id, branch_id=branch_tehran.id, code="CC-20", name="اداری و منابع انسانی")
        cc_sales = CostCenter(company_id=company.id, branch_id=branch_isfahan.id, code="CC-30", name="فروش و بازاریابی")
        db.add_all([cc_tech, cc_admin, cc_sales])
        await db.flush()

        proj_cloud = Project(company_id=company.id, cost_center_id=cc_tech.id, code="PRJ-1405", name="پروژه سامانه ابری ۱۴۰۵")
        db.add(proj_cloud)

        # Finance Accounts (Authorized Evidence Channels)
        fa_tg = FinanceAccount(
            company_id=company.id,
            channel_type=EvidenceSource.TELEGRAM.value,
            account_identifier="pars_finance_bot",
            display_name="حساب مالی تلگرام شرکت پارس",
            is_authorized=True,
        )
        fa_wa = FinanceAccount(
            company_id=company.id,
            channel_type=EvidenceSource.WHATSAPP.value,
            account_identifier="+989120001122",
            display_name="شماره مالی واتساپ شرکت",
            is_authorized=True,
        )
        db.add_all([fa_tg, fa_wa])

        # Bank Accounts
        ba_mellat = BankAccount(
            company_id=company.id,
            bank_name="بانک ملت",
            bank_code="MELLAT",
            account_number="6104337810023456",
            account_name="حساب جاری مرکزی پارس",
            iban="IR450120000000610433781002",
            current_balance=11_400_000_000.0,
        )
        ba_saman = BankAccount(
            company_id=company.id,
            bank_name="بانک سامان",
            bank_code="SAMAN",
            account_number="820-45-9001122-1",
            account_name="حساب عملیاتی و هزینه‌ها",
            iban="IR120560082004509001122001",
            current_balance=2_150_000_000.0,
        )
        db.add_all([ba_mellat, ba_saman])
        await db.flush()

        # Parties (Customers & Vendors)
        cust_alpha = Party(
            company_id=company.id,
            name="شرکت فناوری آلفا",
            normalized_name=normalize_persian_name("شرکت فناوری آلفا"),
            type=PartyType.CUSTOMER.value,
            phone="02188776655",
            tax_id="10102233445",
        )
        cust_sepehr = Party(
            company_id=company.id,
            name="هولدینگ سپهر نوین",
            normalized_name=normalize_persian_name("هولدینگ سپهر نوین"),
            type=PartyType.CUSTOMER.value,
            phone="02144556677",
        )
        cust_ofogh = Party(
            company_id=company.id,
            name="بازرگانی افق گستر",
            normalized_name=normalize_persian_name("بازرگانی افق گستر"),
            type=PartyType.CUSTOMER.value,
            phone="02177889900",
        )
        vend_cloud = Party(
            company_id=company.id,
            name="دیتاسنتر ابر ایران",
            normalized_name=normalize_persian_name("دیتاسنتر ابر ایران"),
            type=PartyType.VENDOR.value,
            phone="02122334455",
            is_verified_vendor=True,
        )
        db.add_all([cust_alpha, cust_sepehr, cust_ofogh, vend_cloud])
        await db.flush()

        # Contracts & Invoices
        today = date.today()
        contract_alpha = Contract(
            company_id=company.id,
            contract_number="2026-41",
            party_id=cust_alpha.id,
            project_id=proj_cloud.id,
            title="قرارداد طراحی و پشتیبانی زیرساخت ابری",
            start_date=today - timedelta(days=90),
            end_date=today + timedelta(days=275),
            total_value=8_500_000_000.0,
        )
        db.add(contract_alpha)
        await db.flush()

        inv_1254 = Invoice(
            company_id=company.id,
            invoice_number="1254",
            invoice_type=InvoiceType.SALES.value,
            party_id=cust_alpha.id,
            contract_id=contract_alpha.id,
            project_id=proj_cloud.id,
            issue_date=today - timedelta(days=12),
            due_date=today + timedelta(days=18),
            total_amount=5_000_000_000.0,
            description="قسط دوم قرارداد پروژه سامانه ابری",
        )
        inv_1255 = Invoice(
            company_id=company.id,
            invoice_number="1255",
            invoice_type=InvoiceType.SALES.value,
            party_id=cust_sepehr.id,
            issue_date=today - timedelta(days=10),
            due_date=today + timedelta(days=20),
            total_amount=3_200_000_000.0,
            description="فروش لایسنس سالانه سیستم هوشمند",
        )
        inv_1256 = Invoice(
            company_id=company.id,
            invoice_number="1256",
            invoice_type=InvoiceType.SALES.value,
            party_id=cust_ofogh.id,
            issue_date=today - timedelta(days=7),
            due_date=today + timedelta(days=10),
            total_amount=1_850_000_000.0,
            description="خدمات مشاوره مالی و پیاده‌سازی",
        )
        inv_1257 = Invoice(
            company_id=company.id,
            invoice_number="1257",
            invoice_type=InvoiceType.SALES.value,
            party_id=cust_alpha.id,
            contract_id=contract_alpha.id,
            issue_date=today - timedelta(days=2),
            due_date=today + timedelta(days=28),
            total_amount=900_000_000.0,
            description="پشتیبانی ماه آذر",
        )
        inv_p301 = Invoice(
            company_id=company.id,
            invoice_number="P-301",
            invoice_type=InvoiceType.PURCHASE.value,
            party_id=vend_cloud.id,
            cost_center_id=cc_tech.id,
            issue_date=today - timedelta(days=5),
            due_date=today + timedelta(days=15),
            total_amount=650_000_000.0,
            description="تمدید سرورهای اختصاصی دیتاسنتر",
        )
        db.add_all([inv_1254, inv_1255, inv_1256, inv_1257, inv_p301])
        await db.flush()

        ev_service = EvidenceService(db)
        tx_service = TransactionService(db)
        case_service = CaseService(db)
        acc_service = AccountingService(db)

        # Historical transactions (40 days ago) for Cash Flow & 30-day comparison
        inv_hist = Invoice(
            company_id=company.id,
            invoice_number="1200",
            invoice_type=InvoiceType.SALES.value,
            party_id=cust_alpha.id,
            contract_id=contract_alpha.id,
            issue_date=today - timedelta(days=45),
            total_amount=4_200_000_000.0,
            paid_amount=4_200_000_000.0,
            status="paid",
            description="قسط اول قرارداد آلفا",
        )
        db.add(inv_hist)
        await db.flush()

        _, hist_in_case = await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_mellat.id,
            "amount": 4_200_000_000.0,
            "transaction_type": "credit",
            "description": "واریز قسط اول قرارداد آلفا - فاکتور ۱۲۰۰",
            "reference_number": "HIST-1200",
            "counterparty_name": "شرکت فناوری آلفا",
            "transaction_date": today - timedelta(days=40),
            "channel": "open_banking",
            "auto_match": False,
        })
        hist_in_case.matched_party_id = cust_alpha.id
        hist_in_case.matched_invoice_id = inv_hist.id
        hist_in_case.confidence_score = 96.0
        await case_service.transition(hist_in_case.id, CaseStatus.FULLY_SETTLED.value, user_id=admin.id)

        _, hist_out_case = await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_saman.id,
            "amount": 1_900_000_000.0,
            "transaction_type": "debit",
            "description": "پرداخت حقوق و مزایای پرسنل ماه گذشته",
            "reference_number": "SAL-140507",
            "transaction_date": today - timedelta(days=36),
            "channel": "open_banking",
            "auto_match": False,
        })
        hist_out_case.cost_center_id = cc_admin.id
        hist_out_case.expense_category = "salary"
        hist_out_case.confidence_score = 92.0
        await case_service.transition(hist_out_case.id, CaseStatus.CONFIRMED.value, user_id=admin.id)
        await acc_service.generate_entry_for_case(hist_out_case, auto_post=True, user_id=admin.id)

        # Scenario 1: 500M Toman (5B IRR) Customer Receipt + Telegram Evidence + Invoice #1254 -> Fully Settled
        await ev_service.create_evidence(
            company_id=company.id,
            finance_account_id=fa_tg.id,
            evidence_type=EvidenceType.MESSAGE.value,
            source=EvidenceSource.TELEGRAM.value,
            source_ref="chat99:101",
            title="اطلاعیه واریز شرکت آلفا در کانال مالی",
            description="۵۰۰ میلیون تومان بابت فاکتور شماره ۱۲۵۴ توسط شرکت آلفا پرداخت شد. شماره پیگیری 998877",
            sender_name="سارا احمدی",
            submitted_by=accountant.id,
        )
        _, case1 = await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_mellat.id,
            "amount": 5_000_000_000.0,
            "transaction_type": "credit",
            "description": "واریز شبا شرکت فناوری آلفا",
            "reference_number": "998877",
            "counterparty_name": "شرکت فناوری آلفا",
            "transaction_date": today - timedelta(days=5),
            "channel": "open_banking",
            "auto_match": True,
        })
        # Post first accounting entry to Sepidar as demo
        if case1:
            await acc_service.generate_entry_for_case(case1, auto_post=True, user_id=admin.id, erp_system="sepidar")
            c1_full = await case_service.get_case(case1.id)
            if c1_full and c1_full.accounting_entries:
                entry = c1_full.accounting_entries[0]
                sync_res = await get_erp_adapter("sepidar").export_entry(entry)
                entry.is_posted = True
                entry.posted_to_erp = True
                entry.erp_system = "sepidar"
                entry.erp_reference = sync_res["erp_reference"]

        # Scenario 2: Partial settlement on Invoice #1255 (1.5B of 3.2B IRR)
        ev_partial = await ev_service.create_evidence(
            company_id=company.id,
            finance_account_id=fa_wa.id,
            evidence_type=EvidenceType.MESSAGE.value,
            source=EvidenceSource.WHATSAPP.value,
            title="پیام واتساپ هولدینگ سپهر نوین",
            description="مبلغ ۱۵۰ میلیون تومان علی‌الحساب بابت فاکتور شماره ۱۲۵۵ واریز شد. پیگیری 776655",
            sender_name="واحد مالی سپهر",
        )
        _, case2 = await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_mellat.id,
            "amount": 1_500_000_000.0,
            "transaction_type": "credit",
            "description": "واریز پایا هولدینگ سپهر نوین",
            "reference_number": "776655",
            "counterparty_name": "هولدینگ سپهر نوین",
            "transaction_date": today - timedelta(days=3),
            "channel": "open_banking",
            "auto_match": True,
        })
        if case2 and ev_partial:
            ev_partial.financial_case_id = case2.id

        # Scenario 3: Employee expense submitted + Bank debit linked & confirmed
        await ev_service.create_evidence(
            company_id=company.id,
            finance_account_id=fa_tg.id,
            evidence_type=EvidenceType.RECEIPT.value,
            source=EvidenceSource.TELEGRAM.value,
            title="رسید خرید سرور و تجهیزات شبکه",
            description="برای شعبه مرکزی تهران، خرید تجهیزات و سرویس از دیتاسنتر ابر ایران به مبلغ ۳۵ میلیون تومان",
            sender_name="علی رضایی",
            submitted_by=employee.id,
            create_expense_case=True,
            cost_center_id=cc_tech.id,
            project_id=proj_cloud.id,
        )
        await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_saman.id,
            "amount": 350_000_000.0,
            "transaction_type": "debit",
            "description": "پرداخت فاکتور تجهیزات دیتاسنتر ابر ایران",
            "reference_number": "EXP-350",
            "counterparty_name": "دیتاسنتر ابر ایران",
            "transaction_date": today - timedelta(days=2),
            "channel": "open_banking",
            "auto_match": True,
        })

        # Scenario 4: Pending Employee Expense waiting for bank payment (triggers new_vendor alert)
        await ev_service.create_evidence(
            company_id=company.id,
            finance_account_id=fa_tg.id,
            evidence_type=EvidenceType.RECEIPT.value,
            source=EvidenceSource.TELEGRAM.value,
            title="رسید لوازم اداری شعبه اصفهان",
            description="برای شعبه اصفهان، خرید لوازم اداری به مبلغ ۲۵ میلیون تومان از فروشگاه نوآوران",
            sender_name="علی رضایی",
            submitted_by=employee.id,
            create_expense_case=True,
            cost_center_id=cc_admin.id,
        )

        # Scenario 5: Over-limit outbound transaction with NO evidence (triggers no_evidence + over_limit)
        await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_saman.id,
            "amount": 850_000_000.0,
            "transaction_type": "debit",
            "description": "برداشت حواله ساتنا - بدون شرح دقیق",
            "reference_number": "UNKN-850",
            "transaction_date": today - timedelta(days=1),
            "channel": "open_banking",
            "auto_match": True,
        })

        # Scenario 6: Inbound payment with amount mismatch (1.8B vs 1.85B on Invoice #1256)
        await ev_service.create_evidence(
            company_id=company.id,
            finance_account_id=fa_tg.id,
            evidence_type=EvidenceType.MESSAGE.value,
            source=EvidenceSource.TELEGRAM.value,
            title="اعلام واریز افق گستر",
            description="۱۸۰ میلیون تومان بابت فاکتور شماره ۱۲۵۶ واریز شد",
            sender_name="مالی افق گستر",
        )
        await tx_service.ingest_transaction({
            "company_id": company.id,
            "bank_account_id": ba_mellat.id,
            "amount": 1_800_000_000.0,
            "transaction_type": "credit",
            "description": "واریز بازرگانی افق گستر",
            "reference_number": "445511",
            "counterparty_name": "بازرگانی افق گستر",
            "transaction_date": today,
            "channel": "open_banking",
            "auto_match": True,
        })

        await db.commit()
        print("Seeded demo company, users, invoices, evidence, financial cases, accounting entries, and exceptions successfully.")

    await close_db()


if __name__ == "__main__":
    asyncio.run(seed())
