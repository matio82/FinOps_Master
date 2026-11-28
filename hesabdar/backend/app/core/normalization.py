"""Persian financial text normalization, amount/currency parsing, and date extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

import jdatetime

PERSIAN_TO_ASCII = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
ARABIC_TO_PERSIAN_CHARS = str.maketrans("يكىة", "یکیه")

# Common comma/thousand separators used in Persian & English text
SEPARATOR_PATTERN = re.compile(r"(?<=\d)[,،٬.](?=\d{3}\b)")


@dataclass
class ExtractedFinancialSignals:
    """Deterministic signals extracted from Persian/English financial messages or OCR text."""

    normalized_text: str
    amounts_raw: list[float] = field(default_factory=list)
    primary_amount_irr: Optional[float] = None
    candidate_amounts_irr: list[float] = field(default_factory=list)
    detected_unit: str = "unknown"  # IRR | TOMAN | unknown
    currency_ambiguous: bool = False
    invoice_references: list[str] = field(default_factory=list)
    tracking_numbers: list[str] = field(default_factory=list)
    contract_references: list[str] = field(default_factory=list)
    dates: list[date] = field(default_factory=list)
    branch_hint: Optional[str] = None
    expense_category_hint: Optional[str] = None
    vendor_hint: Optional[str] = None


def normalize_digits(text: str) -> str:
    """Convert Persian and Arabic-Indic digits to ASCII digits and normalize characters."""
    if not text:
        return ""
    text = text.translate(PERSIAN_TO_ASCII).translate(ARABIC_TO_PERSIAN_CHARS)
    # Remove zero-width non-joiner / non-breaking spaces for cleaner matching
    text = text.replace("\u200c", " ").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def normalize_persian_name(name: str) -> str:
    """Normalize company/person names for reliable fuzzy matching."""
    text = normalize_digits(name).lower()
    # Remove common corporate prefixes/suffixes that add noise
    noise_words = ("شرکت", "موسسه", "فروشگاه", "بازرگانی", "سهامی خاص", "مسئولیت محدود", "آقای", "خانم")
    for w in noise_words:
        text = re.sub(rf"\b{w}\b", " ", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_amounts(text: str) -> tuple[Optional[float], list[float], str, bool]:
    """Extract monetary amounts and convert/disambiguate between Tomans and Rials.

    Returns:
        (primary_irr, candidate_irr_list, detected_unit, currency_ambiguous)
    """
    norm = normalize_digits(text)
    if not norm:
        return None, [], "unknown", False

    # Strip thousand separators cleanly
    cleaned = SEPARATOR_PATTERN.sub("", norm)

    # Match numbers optionally followed by scale & currency words
    pattern = re.compile(
        r"(\d+(?:\.\d+)?)\s*"
        r"(میلیارد|میلیون|ملیون|هزار)?\s*"
        r"(تومان|تومن|ریال|IRR|TMN)?",
        re.IGNORECASE,
    )

    candidates: list[float] = []
    primary_irr: Optional[float] = None
    detected_unit = "unknown"
    ambiguous = False

    for match in pattern.finditer(cleaned):
        num_str, scale, unit = match.groups()
        # Ignore small bare integers that are likely invoice numbers, dates, or quantities unless unit/scale exists
        val = float(num_str)
        if not scale and not unit and val < 10_000:
            continue

        # Check if this number is preceded by invoice/tracking/contract/date keywords (false positive guard)
        start_idx = max(0, match.start() - 25)
        prefix = cleaned[start_idx : match.start()]
        if not scale and not unit and re.search(r"(فاکتور|شماره|پیگیری|رهگیری|کد|قرارداد|شعبه|تلفن|موبایل|کارت)\s*[:#]?\s*$", prefix):
            continue

        multiplier = 1.0
        if scale in ("میلیارد",):
            multiplier = 1_000_000_000.0
        elif scale in ("میلیون", "ملیون"):
            multiplier = 1_000_000.0
        elif scale in ("هزار",):
            multiplier = 1_000.0

        base_amount = val * multiplier

        unit_lower = (unit or "").lower()
        if unit_lower in ("تومان", "تومن", "tmn"):
            detected_unit = "TOMAN"
            irr = base_amount * 10.0
            candidates.append(irr)
            if primary_irr is None:
                primary_irr = irr
        elif unit_lower in ("ریال", "irr"):
            detected_unit = "IRR"
            irr = base_amount
            candidates.append(irr)
            if primary_irr is None:
                primary_irr = irr
        else:
            # Ambiguous currency: in Iranian chat/invoices without explicit unit,
            # could be Tomans (x10 IRR) or already Rials (x1 IRR)
            ambiguous = True
            toman_as_irr = base_amount * 10.0
            as_irr = base_amount
            for c in (toman_as_irr, as_irr):
                if c not in candidates:
                    candidates.append(c)
            if primary_irr is None:
                # Default heuristic: conversational scale words ("میلیون", "تومن") usually mean Tomans in Iran
                primary_irr = toman_as_irr if scale else as_irr

    return primary_irr, candidates, detected_unit, ambiguous


def extract_invoice_references(text: str) -> list[str]:
    """Extract single or multiple invoice numbers from Persian/English text."""
    norm = normalize_digits(text)
    patterns = [
        r"(?:فاکتورهای|فاکتور|صورتحساب|invoices?)\s*(?:شماره|ش|no\.?|number|#)?\s*[:#\-]?\s*([A-Za-z0-9\-/]+(?:\s*(?:و|,|،)\s*(?:فاکتور\s*(?:شماره\s*)?)?[A-Za-z0-9\-/]+)*)",
        r"(?:شماره\s*فاکتور)\s*[:#\-]?\s*([A-Za-z0-9\-/]+)",
        r"\b(INV[-_/]?\d+)\b",
    ]
    refs: list[str] = []
    for p in patterns:
        for m in re.finditer(p, norm, re.IGNORECASE):
            raw_group = m.group(1).strip(" .،,:")
            parts = re.split(r"\s*(?:و|,|،)\s*(?:فاکتور\s*(?:شماره\s*)?)?", raw_group)
            for part in parts:
                ref = part.strip(" .،,:")
                if ref and any(ch.isdigit() for ch in ref) and ref not in refs:
                    refs.append(ref)
    return refs


def extract_tracking_numbers(text: str) -> list[str]:
    """Extract bank tracking / reference numbers from messages or receipts."""
    norm = normalize_digits(text)
    patterns = [
        r"(?:شماره\s*پیگیری|کد\s*پیگیری|رهگیری|شماره\s*ارجاع|مرجع|ref(?:erence)?)\s*[:#\-]?\s*([A-Za-z0-9\-]{4,})",
    ]
    refs: list[str] = []
    for p in patterns:
        for m in re.finditer(p, norm, re.IGNORECASE):
            ref = m.group(1).strip(" .،,:")
            if ref and ref not in refs:
                refs.append(ref)
    return refs


def extract_contract_references(text: str) -> list[str]:
    """Extract contract numbers (e.g., قرارداد #2026-41)."""
    norm = normalize_digits(text)
    pattern = re.compile(
        r"(?:قرارداد|contract)\s*(?:شماره|no\.?|#)?\s*[:#\-]?\s*([A-Za-z0-9\-/]+)",
        re.IGNORECASE,
    )
    refs: list[str] = []
    for m in pattern.finditer(norm):
        ref = m.group(1).strip(" .،,:")
        if ref and ref not in refs:
            refs.append(ref)
    return refs


def extract_dates(text: str) -> list[date]:
    """Extract Jalali (14xx/xx/xx) or Gregorian (20xx-xx-xx) dates and return Gregorian date objects."""
    norm = normalize_digits(text)
    found: list[date] = []

    # Jalali dates: 1390-1499
    for m in re.finditer(r"\b(1[34]\d{2})[/\-](\d{1,2})[/\-](\d{1,2})\b", norm):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            g_date = jdatetime.date(y, mo, d).togregorian()
            if g_date not in found:
                found.append(g_date)
        except ValueError:
            continue

    # Gregorian dates: 2020-2039
    for m in re.finditer(r"\b(20\d{2})[/\-](\d{1,2})[/\-](\d{1,2})\b", norm):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            g_date = datetime(y, mo, d).date()
            if g_date not in found:
                found.append(g_date)
        except ValueError:
            continue

    return found


def extract_branch_and_category_hints(text: str) -> tuple[Optional[str], Optional[str]]:
    """Heuristically extract branch name and expense category from Persian text."""
    norm = normalize_digits(text)

    branch_hint: Optional[str] = None
    branch_match = re.search(r"شعبه\s+([^\n،,\.]+)", norm)
    if branch_match:
        # Take up to 3 words of branch name
        words = branch_match.group(1).strip().split()[:3]
        branch_hint = "شعبه " + " ".join(words)

    category_keywords = {
        "office_supplies": ("لوازم اداری", "نوشت افزار", "کاغذ", "پرینتر", "ملزومات"),
        "travel": ("سفر", "بلیط", "هتل", "اسنپ", "تاکسی", "حمل و نقل", "پیک", "بنزین"),
        "utilities": ("قبض", "برق", "آب", "گاز", "اینترنت", "تلفن"),
        "rent": ("اجاره", "رهن"),
        "equipment": ("تجهیزات", "لپتاپ", "سرور", "سخت افزار", "مبلمان"),
        "marketing": ("تبلیغات", "بازاریابی", "کمپین", "مارکتینگ"),
        "services": ("خدمات", "پشتیبانی", "مشاوره", "طراحی", "تعمیر"),
        "salary": ("حقوق", "دستمزد", "پاداش", "بیمه"),
    }
    category_hint: Optional[str] = None
    for cat, words in category_keywords.items():
        if any(w in norm for w in words):
            category_hint = cat
            break

    return branch_hint, category_hint


def extract_vendor_hint(text: str) -> Optional[str]:
    """Extract vendor/party name after 'از شرکت/فروشگاه/...' in Persian expense descriptions."""
    norm = normalize_digits(text)
    m = re.search(
        r"از\s+((?:شرکت|فروشگاه|دیتاسنتر|موسسه|گروه|آقای|خانم)\s+[^\n،\.]+?)(?:\s+(?:به مبلغ|با مبلغ|بابت|در تاریخ|خرید|پرداخت)|$|[،\.])",
        norm,
    )
    if m:
        return " ".join(m.group(1).strip().split()[:5])
    return None


def extract_signals_from_text(text: str) -> ExtractedFinancialSignals:
    """Run full deterministic financial extraction on Persian/English text."""
    norm = normalize_digits(text)
    primary_irr, candidates, unit, ambiguous = extract_amounts(norm)
    invoice_refs = extract_invoice_references(norm)
    tracking_refs = extract_tracking_numbers(norm)
    contract_refs = extract_contract_references(norm)
    dates = extract_dates(norm)
    branch_hint, category_hint = extract_branch_and_category_hints(norm)
    vendor_hint = extract_vendor_hint(norm)

    return ExtractedFinancialSignals(
        normalized_text=norm,
        amounts_raw=[c for c in candidates[:1]],
        primary_amount_irr=primary_irr,
        candidate_amounts_irr=candidates,
        detected_unit=unit,
        currency_ambiguous=ambiguous,
        invoice_references=invoice_refs,
        tracking_numbers=tracking_refs,
        contract_references=contract_refs,
        dates=dates,
        branch_hint=branch_hint,
        expense_category_hint=category_hint,
        vendor_hint=vendor_hint,
    )
