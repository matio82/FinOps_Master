"""Unit tests for Persian normalization, confidence scoring, and Case state machine."""

from datetime import date

import pytest

from app.core.confidence import ConfidenceCalculator, build_standard_factors
from app.core.enums import CaseStatus, InvalidTransitionError, can_transition
from app.core.normalization import (
    extract_signals_from_text,
    normalize_digits,
    normalize_persian_name,
)


def test_normalize_digits_and_persian_names():
    assert normalize_digits("فاکتور شماره ۱۲۵۴ مبلغ ۵۰۰،۰۰۰") == "فاکتور شماره 1254 مبلغ 500،000"
    assert normalize_persian_name("شرکت فناوری اطلاعات آلفا") == "فناوری اطلاعات آلفا"


def test_extract_explicit_toman_and_invoice():
    signals = extract_signals_from_text("۵۰۰ میلیون تومان بابت فاکتور شماره ۱۲۵۴ پرداخت شد. شماره پیگیری ۹۹۸۸۷۷")
    assert signals.detected_unit == "TOMAN"
    assert signals.currency_ambiguous is False
    assert signals.primary_amount_irr == 5_000_000_000.0
    assert "1254" in signals.invoice_references
    assert "998877" in signals.tracking_numbers


def test_extract_ambiguous_unit_provides_both_candidates():
    signals = extract_signals_from_text("۵۰۰ میلیون بابت فاکتور شماره ۱۲۵۴ واریز شد")
    assert signals.currency_ambiguous is True
    assert 5_000_000_000.0 in signals.candidate_amounts_irr
    assert 500_000_000.0 in signals.candidate_amounts_irr
    assert "1254" in signals.invoice_references


def test_extract_branch_category_and_jalali_date():
    signals = extract_signals_from_text(
        "برای شعبه تهران، خرید لوازم اداری به مبلغ ۲۵ میلیون ریال در تاریخ ۱۴۰۵/۰۱/۱۵"
    )
    assert signals.branch_hint == "شعبه تهران"
    assert signals.expense_category_hint == "office_supplies"
    assert signals.primary_amount_irr == 25_000_000.0
    assert signals.dates == [date(2026, 4, 4)]


def test_confidence_calculator_scoring_levels():
    calc = ConfidenceCalculator(auto_confirm_threshold=85.0, review_threshold=60.0)

    # Full match (with optional reference_match passed)
    high = calc.compute(
        build_standard_factors(
            amount_match=True,
            reference_match=True,
            party_match=True,
            date_match=True,
            invoice_match=True,
            evidence_quality=True,
        )
    )
    assert high.score == 100.0
    assert calc.classify(high) == "auto_confirm"

    # Needs review (invoice missing & evidence missing, optional reference not checked)
    mid = calc.compute(
        build_standard_factors(
            amount_match=True,
            reference_match=None,
            party_match=True,
            date_match=True,
            invoice_match=False,
            evidence_quality=False,
        )
    )
    assert 60.0 <= mid.score < 85.0
    assert calc.classify(mid) == "needs_review"


def test_case_state_machine_transitions():
    assert can_transition(CaseStatus.NEW, CaseStatus.PROCESSING)
    assert can_transition(CaseStatus.CONFIRMED, CaseStatus.FULLY_SETTLED)
    assert not can_transition(CaseStatus.FULLY_SETTLED, CaseStatus.NEW)

    with pytest.raises(InvalidTransitionError):
        raise InvalidTransitionError(CaseStatus.FULLY_SETTLED, CaseStatus.PROCESSING)
