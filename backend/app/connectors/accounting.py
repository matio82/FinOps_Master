"""Accounting & ERP Adapters - Sepidar, Holoo, and Excel CSV voucher exporters."""

import csv
import io
import uuid
from abc import ABC, abstractmethod
from typing import Any

from app.models.accounting_entry import AccountingEntry


class BaseERPAdapter(ABC):
    """Base interface for existing accounting software integrations."""

    system_name: str = "custom"

    @abstractmethod
    async def format_voucher(self, entry: AccountingEntry) -> dict[str, Any]:
        """Convert an AccountingEntry into the target ERP's voucher payload."""

    async def export_entry(self, entry: AccountingEntry) -> dict[str, Any]:
        """Stage/export voucher and return sync metadata."""
        payload = await self.format_voucher(entry)
        return {
            "synced": True,
            "erp_system": self.system_name,
            "erp_reference": f"{self.system_name.upper()}-{entry.entry_number or uuid.uuid4().hex[:8]}",
            "payload": payload,
        }


class SepidarAdapter(BaseERPAdapter):
    """Adapter formatting vouchers for Sepidar System (سپیدار)."""

    system_name = "sepidar"

    async def format_voucher(self, entry: AccountingEntry) -> dict[str, Any]:
        return {
            "VoucherNumber": entry.entry_number,
            "Date": entry.entry_date.strftime("%Y-%m-%d"),
            "Description": entry.description or "",
            "VoucherType": 1 if entry.entry_type == "journal" else 2,
            "Items": [
                {
                    "SLCode": entry.debit_account.split(" - ")[0],
                    "DLCode": str(entry.cost_center_id) if entry.cost_center_id else None,
                    "Debit": float(entry.amount),
                    "Credit": 0.0,
                    "Description": entry.description or "",
                },
                {
                    "SLCode": entry.credit_account.split(" - ")[0],
                    "DLCode": None,
                    "Debit": 0.0,
                    "Credit": float(entry.amount),
                    "Description": entry.description or "",
                },
            ],
        }


class HolooAdapter(BaseERPAdapter):
    """Adapter formatting vouchers for Holoo accounting software (هلو)."""

    system_name = "holoo"

    async def format_voucher(self, entry: AccountingEntry) -> dict[str, Any]:
        return {
            "SanadNo": entry.entry_number,
            "SanadDate": entry.entry_date.strftime("%Y-%m-%d"),
            "Sharh": entry.description or "",
            "Rows": [
                {"Moein": entry.debit_account, "Bed": float(entry.amount), "Bes": 0.0},
                {"Moein": entry.credit_account, "Bed": 0.0, "Bes": float(entry.amount)},
            ],
        }


class ExcelCSVAdapter(BaseERPAdapter):
    """Exports accounting entries as UTF-8 BOM CSV compatible with Excel / manual ERP import."""

    system_name = "excel"

    async def format_voucher(self, entry: AccountingEntry) -> dict[str, Any]:
        return {
            "entry_number": entry.entry_number,
            "date": entry.entry_date.strftime("%Y-%m-%d"),
            "debit_account": entry.debit_account,
            "credit_account": entry.credit_account,
            "amount": float(entry.amount),
            "description": entry.description or "",
        }

    async def export_batch_csv(self, entries: list[AccountingEntry]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["شماره سند", "تاریخ", "نوع", "حساب بدهکار", "حساب بستانکار", "مبلغ (ریال)", "شرح", "وضعیت ثبت"])
        for e in entries:
            writer.writerow([
                e.entry_number or "",
                e.entry_date.strftime("%Y-%m-%d"),
                e.entry_type,
                e.debit_account,
                e.credit_account,
                f"{float(e.amount):.0f}",
                e.description or "",
                "ثبت‌شده" if e.is_posted else "پیش‌نویس",
            ])
        return "\ufeff" + buf.getvalue()


def get_erp_adapter(erp_system: str) -> BaseERPAdapter:
    mapping = {
        "sepidar": SepidarAdapter(),
        "holoo": HolooAdapter(),
        "excel": ExcelCSVAdapter(),
    }
    return mapping.get(erp_system.lower(), SepidarAdapter())
