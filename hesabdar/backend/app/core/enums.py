"""Core enums and state machine for Financial Cases and Controls."""

import enum


class CaseStatus(str, enum.Enum):
    """Lifecycle states of a Financial Case."""

    NEW = "new"
    PROCESSING = "processing"
    EVIDENCE_FOUND = "evidence_found"
    MATCHED = "matched"
    PENDING_APPROVAL = "pending_approval"
    CONFIRMED = "confirmed"
    PARTIALLY_SETTLED = "partially_settled"
    FULLY_SETTLED = "fully_settled"
    MISMATCH = "mismatch"
    NEEDS_REVIEW = "needs_review"
    REJECTED = "rejected"


class CaseOriginType(str, enum.Enum):
    """How a Financial Case was initiated."""

    BANK_TRANSACTION = "bank_transaction"
    EMPLOYEE_EXPENSE = "employee_expense"
    MANUAL = "manual"


class TransactionType(str, enum.Enum):
    CREDIT = "credit"  # واریز به حساب
    DEBIT = "debit"    # برداشت از حساب


class InvoiceType(str, enum.Enum):
    SALES = "sales"        # فاکتور فروش (دریافتنی - AR)
    PURCHASE = "purchase"  # فاکتور خرید (پرداختنی - AP)


class EvidenceType(str, enum.Enum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    CONTRACT = "contract"
    PURCHASE_ORDER = "purchase_order"
    REMITTANCE = "remittance"  # حواله
    MESSAGE = "message"
    VOICE = "voice"
    ERP_DATA = "erp_data"
    OTHER = "other"


class EvidenceSource(str, enum.Enum):
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    SMS = "sms"
    UPLOAD = "upload"
    ERP = "erp"
    ACCOUNTING_SOFTWARE = "accounting_software"
    BANK_API = "bank_api"
    BANK_IMPORT = "bank_import"


class MatchType(str, enum.Enum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    PARTIAL = "partial"
    MANUAL = "manual"


class PartyType(str, enum.Enum):
    CUSTOMER = "customer"
    VENDOR = "vendor"
    EMPLOYEE = "employee"
    OTHER = "other"


class ExpenseCategory(str, enum.Enum):
    OFFICE_SUPPLIES = "office_supplies"
    TRAVEL = "travel"
    SALARY = "salary"
    UTILITIES = "utilities"
    MARKETING = "marketing"
    RENT = "rent"
    EQUIPMENT = "equipment"
    SERVICES = "services"
    INVENTORY = "inventory"
    TAX_FEES = "tax_fees"
    OTHER = "other"


class SeverityLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExceptionType(str, enum.Enum):
    NO_EVIDENCE = "no_evidence"
    AMOUNT_MISMATCH = "amount_mismatch"
    DUPLICATE_INVOICE = "duplicate_invoice"
    MISSING_PAYMENT = "missing_payment"
    UNMATCHED_TRANSACTION = "unmatched_transaction"
    OVER_LIMIT = "over_limit"
    NEW_VENDOR = "new_vendor"
    UNUSUAL_EXPENSE = "unusual_expense"
    CURRENCY_AMBIGUOUS = "currency_ambiguous"
    UNAUTHORIZED_SOURCE = "unauthorized_source"


class ExceptionStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    ACCOUNTANT = "accountant"
    EMPLOYEE = "employee"
    VIEWER = "viewer"


class ERPSystem(str, enum.Enum):
    SEPIDAR = "sepidar"
    HOLOO = "holoo"
    EXCEL = "excel"
    CUSTOM = "custom"


# --- State Machine Transitions ---

VALID_TRANSITIONS: dict[CaseStatus, list[CaseStatus]] = {
    CaseStatus.NEW: [
        CaseStatus.PROCESSING,
        CaseStatus.EVIDENCE_FOUND,
        CaseStatus.PENDING_APPROVAL,
        CaseStatus.NEEDS_REVIEW,
        CaseStatus.CONFIRMED,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
    ],
    CaseStatus.PROCESSING: [
        CaseStatus.EVIDENCE_FOUND,
        CaseStatus.MATCHED,
        CaseStatus.PENDING_APPROVAL,
        CaseStatus.MISMATCH,
        CaseStatus.NEEDS_REVIEW,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
    ],
    CaseStatus.EVIDENCE_FOUND: [
        CaseStatus.MATCHED,
        CaseStatus.PENDING_APPROVAL,
        CaseStatus.MISMATCH,
        CaseStatus.NEEDS_REVIEW,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
    ],
    CaseStatus.MATCHED: [
        CaseStatus.PENDING_APPROVAL,
        CaseStatus.CONFIRMED,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
        CaseStatus.NEEDS_REVIEW,
    ],
    CaseStatus.PENDING_APPROVAL: [
        CaseStatus.CONFIRMED,
        CaseStatus.REJECTED,
        CaseStatus.NEEDS_REVIEW,
        CaseStatus.MATCHED,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
    ],
    CaseStatus.CONFIRMED: [
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
        CaseStatus.NEEDS_REVIEW,
    ],
    CaseStatus.PARTIALLY_SETTLED: [
        CaseStatus.FULLY_SETTLED,
        CaseStatus.NEEDS_REVIEW,
    ],
    CaseStatus.FULLY_SETTLED: [CaseStatus.NEEDS_REVIEW],  # Reopen allowed only via policy with reason + audit
    CaseStatus.MISMATCH: [
        CaseStatus.PROCESSING,
        CaseStatus.MATCHED,
        CaseStatus.NEEDS_REVIEW,
        CaseStatus.CONFIRMED,
        CaseStatus.REJECTED,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
    ],
    CaseStatus.NEEDS_REVIEW: [
        CaseStatus.PROCESSING,
        CaseStatus.MATCHED,
        CaseStatus.PENDING_APPROVAL,
        CaseStatus.CONFIRMED,
        CaseStatus.PARTIALLY_SETTLED,
        CaseStatus.FULLY_SETTLED,
        CaseStatus.REJECTED,
    ],
    CaseStatus.REJECTED: [CaseStatus.NEEDS_REVIEW],  # Reopen allowed only via policy with reason + audit
}


def can_transition(current: CaseStatus, target: CaseStatus) -> bool:
    """Check if a state transition is valid."""
    return target in VALID_TRANSITIONS.get(current, [])


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""

    def __init__(self, current: CaseStatus, target: CaseStatus):
        self.current = current
        self.target = target
        super().__init__(
            f"Invalid transition: {current.value} -> {target.value}. "
            f"Valid targets: {[s.value for s in VALID_TRANSITIONS.get(current, [])]}"
        )
