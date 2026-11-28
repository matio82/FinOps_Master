# Architecture Decision Records (ADR)

## ADR-001: Modular Monolith with PostgreSQL as Single Source of Truth
- **Status**: Accepted
- **Decision**: Consolidate transactional ledger, JSONB raw payloads, evidence metadata, and audit logs into PostgreSQL (with SQLAlchemy 2.0 `Uuid` and `JSON().with_variant(JSONB, "postgresql")` for local SQLite testability), removing unused MongoDB runtime dependencies.
- **Rationale**: Financial workflows require strict ACID transactions across `BankTransaction`, `FinancialCase`, `SettlementAllocation`, and `Invoice` balances. Eliminating dual-DB split simplifies backups, migrations, and consistency.

## ADR-002: Evidence-First & Non-Authoritative AI
- **Status**: Accepted
- **Decision**: AI/LLM providers never serve as the autonomous source of truth. Matching combines deterministic rules (`normalization.py`, `confidence.py`) with AI extraction (`llm_client.py`), and blocking anomalies (`no_evidence`, `over_limit`, `duplicate_invoice`, `amount_mismatch`, `new_vendor`) mandate human review.
- **Rationale**: Prevents hallucinated bookings and guarantees every accounting entry traces back to verifiable bank/document evidence.

## ADR-003: Canonical Monetary Storage in IRR + Explicit Ambiguity Detection
- **Status**: Accepted
- **Decision**: Store all normalized ledger amounts in `IRR` (`Numeric(20, 2)`), while Persian text extraction explicitly records `detected_unit` (`IRR`, `TOMAN`, or `unknown`) and raises `currency_ambiguous` when unit omission cannot be disambiguated by corroborating records.
- **Rationale**: Iranian bank feeds and ERPs (Sepidar/Holoo) use Rials, whereas human communication commonly uses Tomans.

## ADR-004: Provider-Based AI Abstraction (Gemini / OpenAI / Claude + Offline Deterministic Fallback)
- **Status**: Accepted
- **Decision**: Route all extraction, vision OCR, voice transcription, and natural-language Q&A through `LLMClient` supporting Google Gemini, OpenAI, and Anthropic Claude, while deterministic Persian parsing ensures core extraction remains operational if external AI providers are unreachable.
- **Rationale**: Avoids vendor lock-in and ensures graceful degradation.

## ADR-005: Adapter Pattern for Banks & Accounting ERPs (Sepidar / Holoo / Excel)
- **Status**: Accepted
- **Decision**: Isolate bank ingestion behind `BaseBankConnector` + `BankStatementCSVImporter` (with flexible column mapping) and ERP posting behind `BaseERPAdapter` + idempotent `SyncJob` tracking.
- **Rationale**: Most Iranian businesses run Sepidar/Holoo on-premise without public cloud APIs; standard CSV/Excel import/export and previewed sync jobs provide immediate production utility without faking unsupported live integrations.

## ADR-006: Symmetric Encryption for Stored Integration Credentials & Data Masking
- **Status**: Accepted
- **Decision**: Encrypt `BankAccount.api_config` and `FinanceAccount.config_json` at rest using `Fernet` derived from `SECRET_KEY`, exclude raw secrets from all API response schemas, and mask card numbers/accounts in UI/API summaries.
- **Rationale**: Prevents credential leakage via API responses, database snapshots, or logs.
