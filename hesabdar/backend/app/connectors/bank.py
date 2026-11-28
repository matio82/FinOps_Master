"""Bank Connectors - Open Banking API base interface and flexible CSV Statement Importer."""

import csv
import io
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any, Optional

from app.core.normalization import extract_dates, normalize_digits


class BaseBankConnector(ABC):
    """Abstract connector for Open Banking APIs (Finnotech, Faraboom, direct bank APIs)."""

    @abstractmethod
    async def fetch_transactions(
        self, account_number: str, from_date: date, to_date: date
    ) -> list[dict[str, Any]]:
        """Fetch normalized bank transactions for the given account and date range."""


class BankStatementCSVImporter:
    """Parses Iranian & standard bank CSV exports with optional custom column mapping."""

    @staticmethod
    def parse_csv_bytes(
        content: bytes,
        bank_account_id: uuid.UUID,
        company_id: Optional[uuid.UUID] = None,
        auto_match: bool = True,
        column_mapping: Optional[dict[str, str]] = None,
    ) -> list[dict[str, Any]]:
        text = content.decode("utf-8-sig", errors="ignore")
        reader = csv.DictReader(io.StringIO(text))
        rows: list[dict[str, Any]] = []
        cmap = {k: normalize_digits(v).strip().lower() for k, v in (column_mapping or {}).items() if v}

        for raw in reader:
            norm_row = {
                normalize_digits(str(k)).strip().lower(): normalize_digits(str(v or "")).strip()
                for k, v in raw.items()
            }

            credit_str = norm_row.get(cmap.get("credit", "")) or norm_row.get("بستانکار") or norm_row.get("واریز") or norm_row.get("credit") or ""
            debit_str = norm_row.get(cmap.get("debit", "")) or norm_row.get("بدهکار") or norm_row.get("برداشت") or norm_row.get("debit") or ""
            amount_str = norm_row.get(cmap.get("amount", "")) or norm_row.get("مبلغ") or norm_row.get("amount") or ""

            credit_val = _parse_num(credit_str)
            debit_val = _parse_num(debit_str)

            if credit_val > 0:
                tx_type = "credit"
                amount = credit_val
            elif debit_val > 0:
                tx_type = "debit"
                amount = debit_val
            else:
                raw_amt = _parse_num(amount_str)
                if raw_amt == 0:
                    continue
                tx_type = "credit" if raw_amt > 0 else "debit"
                amount = abs(raw_amt)

            date_raw = (
                norm_row.get(cmap.get("date", ""))
                or norm_row.get("تاریخ")
                or norm_row.get("date")
                or norm_row.get("transaction_date")
                or ""
            )
            parsed_dates = extract_dates(date_raw)
            tx_date = parsed_dates[0] if parsed_dates else datetime.utcnow().date()

            ref = (
                norm_row.get(cmap.get("reference", ""))
                or norm_row.get("شماره پیگیری")
                or norm_row.get("شماره سند")
                or norm_row.get("reference")
                or norm_row.get("reference_number")
                or None
            )
            desc = (
                norm_row.get(cmap.get("description", ""))
                or norm_row.get("شرح")
                or norm_row.get("توضیحات")
                or norm_row.get("description")
                or None
            )
            cp_name = (
                norm_row.get(cmap.get("counterparty_name", ""))
                or norm_row.get("طرف حساب")
                or norm_row.get("counterparty_name")
                or None
            )
            cp_acc = (
                norm_row.get(cmap.get("counterparty_account", ""))
                or norm_row.get("حساب مقصد")
                or norm_row.get("شماره حساب")
                or norm_row.get("counterparty_account")
                or None
            )

            rows.append({
                "company_id": company_id,
                "bank_account_id": bank_account_id,
                "amount": amount,
                "transaction_type": tx_type,
                "description": desc,
                "reference_number": ref,
                "counterparty_name": cp_name,
                "counterparty_account": cp_acc,
                "transaction_date": tx_date,
                "currency": "IRR",
                "channel": "bank_import",
                "raw_data": raw,
                "auto_match": auto_match,
            })

        return rows


def _parse_num(val: str) -> float:
    cleaned = val.replace(",", "").replace("،", "").replace(" ", "")
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0
