# FinOps (Hesabdar) - Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    COMPANY ||--o{ USER : employs
    COMPANY ||--o{ BRANCH : owns
    COMPANY ||--o{ COST_CENTER : defines
    COMPANY ||--o{ PROJECT : runs
    COMPANY ||--o{ FINANCE_ACCOUNT : authorizes
    COMPANY ||--o{ BANK_ACCOUNT : holds
    COMPANY ||--o{ PARTY : trades_with
    COMPANY ||--o{ FINANCIAL_CASE : owns

    PARTY ||--o{ CONTRACT : signs
    PARTY ||--o{ INVOICE : billed_on
    BANK_ACCOUNT ||--o{ BANK_TRANSACTION : records

    BANK_TRANSACTION ||--o{ FINANCIAL_CASE : anchors
    FINANCIAL_CASE ||--o{ EVIDENCE : supported_by
    FINANCIAL_CASE ||--o{ MATCH_RESULT : produces
    FINANCIAL_CASE ||--o{ SETTLEMENT_ALLOCATION : settles
    INVOICE ||--o{ SETTLEMENT_ALLOCATION : receives
    FINANCIAL_CASE ||--o{ ACCOUNTING_ENTRY : generates
    ACCOUNTING_ENTRY ||--o{ SYNC_JOB : dispatches
    FINANCIAL_CASE ||--o{ FINANCIAL_EXCEPTION : triggers
    FINANCIAL_CASE ||--o{ AUDIT_LOG : records
    COMPANY ||--o{ NOTIFICATION : alerts
```

## Key Data Integrity Rules
- **Multi-tenancy**: Every transactional and master entity carries `company_id` indexed and enforced in all API dependencies (`resolve_company_scope`).
- **Idempotency**:
  - `Evidence` stores `file_hash` (SHA-256) to reject or deduplicate repeated uploads within a company.
  - `BankTransaction` deduplicates on `(company_id, bank_account_id, reference_number)` and stores untouched `raw_data`.
  - `SyncJob` uses an `idempotency_key` (`entry_id + erp_system`) so retrying an accounting export never duplicates vouchers in target software.
- **Immutability & Audit**:
  - `AuditLog` is append-only (`old_value`, `new_value`, `actor_type`, `actor_id`, `confidence_score`, `ai_model`, `matching_rules`, `reasoning`).
  - `Evidence` preserves `ocr_text` raw output separately from user-corrected `extracted_data`.
- **Precision**: All monetary fields use `Numeric(20, 2)` in canonical `IRR` (Rials), eliminating IEEE-754 float rounding errors in storage.
