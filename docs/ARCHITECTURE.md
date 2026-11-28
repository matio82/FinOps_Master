# FinOps (Hesabdar) - System Architecture

## 1. Architectural Style: Modular Monolith
FinOps is built as an **Evidence-first Modular Monolith** with strict multi-tenant organization isolation (`company_id`), clean adapter boundaries for external banks/accounting ERPs/messaging channels, and an interchangeable AI provider layer (Google Gemini, OpenAI, Anthropic Claude).

```text
+-------------------------------------------------------------------------+
|                       Next.js 15 Persian RTL Frontend                   |
|  Dashboard | Transactions | Inbox/OCR | Cases & Graph | Matching Review |
|  Invoices & Parties | Integrations | Reports | Settings & Audit Logs    |
+-----------------------------------+-------------------------------------+
                                    | HTTPS / REST (JWT + RBAC)
+-----------------------------------v-------------------------------------+
|                       FastAPI Modular Monolith                          |
|  - Identity & Access (JWT, bcrypt, RBAC, Tenant Isolation)              |
|  - Organizations & Policies (Company, Branch, CostCenter, Project)      |
|  - Banking & Ingestion (Open Banking Adapter, CSV Mapper, Dedupe)       |
|  - Documents & Evidence (SHA-256 Hash, Raw Retention, OCR + Editing)    |
|  - Financial Case Engine (Bidirectional Lifecycle + Reopen + Audit)     |
|  - Matching Engine (Deterministic Rules + Confidence + AI Enrichment)   |
|  - Accounting & Sync Jobs (Double-Entry, Preview, Idempotent ERP Sync)  |
|  - Notifications & Reporting (Alerts, P&L, AR/AP, CSV/Excel Exports)    |
+------------------+----------------------------------+-------------------+
                   |                                  |
     +-------------v--------------+     +-------------v--------------+
     | PostgreSQL / SQLite Async  |     |  Celery + Redis (Optional) |
     | ACID Ledger + JSONB + Audit|     |  OCR / Batch Matching Jobs |
     +----------------------------+     +----------------------------+
```

## 2. Core Financial Flow (10-Step Pipeline)
1. **Ingestion (`banking` / `integrations` / `webhooks`)**: Receives bank transactions (API/CSV/manual) or authorized evidence (Telegram, WhatsApp, Email, Web upload).
2. **Immutable Raw Retention & Hash Dedupe**: Computes SHA-256 `file_hash` on uploaded documents and checks `(company_id, bank_account_id, reference_number)` / external keys on transactions to enforce idempotency.
3. **Persian Normalization (`core/normalization.py`)**: Normalizes Arabic/Persian glyphs (`ي/ی`, `ك/ک`), ZWNJ, Persian/Arabic digits (`۰-۹`), currency units (`IRR` vs `TOMAN` with explicit ambiguity flagging), Jalali dates (`jdatetime`), and tracking/invoice numbers while keeping raw values intact.
4. **OCR / Multimodal Extraction (`ai/engine.py`)**: Extracts structured data from images/PDFs/audio via PyMuPDF, PaddleOCR/Tesseract, or Gemini/OpenAI Vision with confidence metadata; accountants can manually correct extracted fields while preserving raw OCR text.
5. **Financial Case Creation/Linking (`services/case_service.py`)**: Anchors every event in a `FinancialCase` (`bank_transaction` or `employee_expense` origin).
6. **Candidate Matching (`services/matching_service.py`)**: Scores candidate `Party`, `Invoice`, `Contract`, and `Evidence` records using deterministic rules + AI signals.
7. **Confidence Scoring & Explainability (`core/confidence.py`)**: Produces weighted factor breakdown (`amount_match`, `party_match`, `invoice_match`, `date_match`, `evidence_quality`, `reference_match`) and stores `ai_model` + `ai_version`.
8. **Policy-Controlled Decision (`services/exception_service.py`)**: Emits blocking exceptions (`no_evidence`, `amount_mismatch`, `duplicate_invoice`, `over_limit`, `new_vendor`, `unusual_expense`, `currency_ambiguous`) and notifications; ambiguous or sensitive cases route to human review (`needs_review` / `pending_approval`).
9. **Controlled Accounting Sync (`services/accounting_service.py` + `connectors/accounting.py`)**: Generates balanced double-entry vouchers, exposes preview, and dispatches idempotent `SyncJob` payloads to Sepidar, Holoo, or Excel CSV with retry tracking.
10. **Settlement & Reopen Policy**: Allocates 1-to-N / N-to-1 settlements via `SettlementAllocation`, transitions to `fully_settled`, and permits authorized reopening only with a mandatory reason recorded in `AuditLog`.

## 3. Module Map (`backend/app/`)
- `core/`: `config`, `security` (JWT, bcrypt, Fernet encryption), `enums` (state machine), `normalization`, `confidence`
- `models/`: SQLAlchemy 2.0 cross-dialect (`PostgreSQL` + `SQLite`) models
- `services/`: `case_service`, `transaction_service`, `evidence_service`, `matching_service`, `exception_service`, `accounting_service`, `notification_service`, `dashboard_service`, `counter_service`
- `ai/`: `llm_client` (Provider-based: Gemini, OpenAI, Claude), `engine`
- `connectors/`: `bank` (Open Banking interface + CSV column-mapping importer), `accounting` (Sepidar, Holoo, Excel adapters)
- `graph/`: `service.py` (`FinancialEvidenceGraph`)
- `api/v1/` & `api/webhooks/`: OpenAPI-documented REST routers and authorized Telegram webhook
- `workers/`: Celery async tasks for background matching and missing-payment sweeps
