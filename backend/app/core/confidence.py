"""Confidence scoring for AI & rule-based matching decisions.

Every matching decision carries an explainable confidence score (0-100)
computed from weighted evidence factors with explicit passed/failed/missing reasons.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ConfidenceFactor:
    """A single factor contributing to the confidence score."""

    name: str
    weight: float  # 0.0 - 1.0
    passed: Optional[bool] = None  # None = not found / not checked
    detail: str = ""
    required: bool = True

    @property
    def contribution(self) -> float:
        """Weighted contribution of this factor."""
        if self.passed is True:
            return self.weight
        return 0.0


@dataclass
class ConfidenceResult:
    """Result of a confidence computation."""

    score: float  # 0-100
    factors: List[ConfidenceFactor] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": round(self.score, 1),
            "factors": [
                {
                    "name": f.name,
                    "weight": f.weight,
                    "passed": f.passed,
                    "required": f.required,
                    "detail": f.detail,
                }
                for f in self.factors
            ],
            "reasons": self.reasons,
            "warnings": self.warnings,
            "unknowns": self.unknowns,
        }


class ConfidenceCalculator:
    """Computes confidence scores from weighted factors."""

    def __init__(self, auto_confirm_threshold: float = 85.0, review_threshold: float = 60.0):
        self.auto_confirm_threshold = auto_confirm_threshold
        self.review_threshold = review_threshold

    def compute(self, factors: List[ConfidenceFactor]) -> ConfidenceResult:
        """Compute overall confidence from factors.

        - Required factors always count toward total weight (missing required evidence lowers score).
        - Optional factors (required=False) count only when evaluated (passed is not None).
        """
        active_factors = [f for f in factors if f.required or f.passed is not None]
        total_weight = sum(f.weight for f in active_factors)
        if total_weight == 0:
            return ConfidenceResult(score=0.0, factors=factors)

        earned = sum(f.contribution for f in active_factors)
        score = (earned / total_weight) * 100.0

        reasons = [f.detail or f.name for f in active_factors if f.passed is True]
        warnings = [f.detail or f.name for f in active_factors if f.passed is False]
        unknowns = [f.detail or f.name for f in active_factors if f.passed is None]

        return ConfidenceResult(
            score=round(score, 1),
            factors=factors,
            reasons=reasons,
            warnings=warnings,
            unknowns=unknowns,
        )

    def classify(self, result: ConfidenceResult) -> str:
        """Classify a confidence result into a decision category."""
        if result.score >= self.auto_confirm_threshold:
            return "auto_confirm"
        if result.score >= self.review_threshold:
            return "needs_review"
        return "reject"


STANDARD_FACTORS = {
    "amount_match": 0.30,
    "party_match": 0.20,
    "invoice_match": 0.20,
    "date_match": 0.10,
    "evidence_quality": 0.10,
    "reference_match": 0.10,  # Optional unless reference data exists
}


def build_standard_factors(
    amount_match: Optional[bool] = None,
    reference_match: Optional[bool] = None,
    party_match: Optional[bool] = None,
    date_match: Optional[bool] = None,
    invoice_match: Optional[bool] = None,
    evidence_quality: Optional[bool] = None,
    details: Optional[Dict[str, str]] = None,
) -> List[ConfidenceFactor]:
    """Build a standard set of confidence factors."""
    details = details or {}
    return [
        ConfidenceFactor(
            "amount_match",
            STANDARD_FACTORS["amount_match"],
            amount_match,
            details.get("amount_match", "مبلغ تطبیق داده نشده است"),
            required=True,
        ),
        ConfidenceFactor(
            "party_match",
            STANDARD_FACTORS["party_match"],
            party_match,
            details.get("party_match", "طرف حساب مشخص نیست"),
            required=True,
        ),
        ConfidenceFactor(
            "invoice_match",
            STANDARD_FACTORS["invoice_match"],
            invoice_match,
            details.get("invoice_match", "شماره فاکتور پیدا نشد"),
            required=True,
        ),
        ConfidenceFactor(
            "date_match",
            STANDARD_FACTORS["date_match"],
            date_match,
            details.get("date_match", "بازه زمانی قابل ارزیابی نیست"),
            required=True,
        ),
        ConfidenceFactor(
            "evidence_quality",
            STANDARD_FACTORS["evidence_quality"],
            evidence_quality,
            details.get("evidence_quality", "مدرک پشتیبان معتبر ثبت نشده است"),
            required=True,
        ),
        ConfidenceFactor(
            "reference_match",
            STANDARD_FACTORS["reference_match"],
            reference_match,
            details.get("reference_match", ""),
            required=False,
        ),
    ]
