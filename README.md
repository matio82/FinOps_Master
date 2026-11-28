# FinOps (Hesabdar) - Financial Operating Layer

## Intelligent Financial Operations System

An Evidence-first AI financial operating layer that connects bank accounts/statements, collects authorized financial evidence (Telegram, WhatsApp, Email, Uploads), builds traceable Financial Cases & Evidence Graphs, scores matching confidence, manages financial exceptions, and syncs accounting vouchers to existing ERPs (Sepidar, Holoo, Excel).

## Tech Stack

- **Backend**: Python 3.12 + FastAPI + SQLAlchemy (Async)
- **Database**: PostgreSQL (JSONB) / SQLite (`aiosqlite`) for local testing
- **Queue**: Celery + Redis
- **Frontend**: Next.js 15 + React 19 + Tailwind CSS (Persian RTL)
- **AI & OCR**: Deterministic Persian Normalization + OpenAI / Claude / Whisper + PyMuPDF / PaddleOCR / Tesseract
- **Infrastructure**: Docker + Docker Compose

## Architecture

```text
Authorized Sources (Bank / Telegram / WhatsApp / Email / Receipts)
  -> Evidence Extraction & Persian Normalization (IRR / Jalali)
  -> Financial Case Engine (Bidirectional: Bank-first or Employee Expense-first)
  -> Confidence Scorer + Exception Control Engine
  -> Financial Evidence Graph + Accounting Entry + Settlement Allocation
  -> Existing Accounting Software (Sepidar / Holoo / Excel)
```

## Quick Start

### Option 1: Docker Compose
```bash
cp .env.example .env
docker compose up -d
```

### Option 2: Local Development (without Docker)
```bash
# Backend
cd backend
.venv\Scripts\activate  # or source .venv/bin/activate
set DATABASE_URL=sqlite+aiosqlite:///./hesabdar.db
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm run dev
```

- API: `http://localhost:8000`
- OpenAPI Docs: `http://localhost:8000/docs`
- Frontend: `http://localhost:3000`

## Running Tests
```bash
cd backend
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe -m ruff check app tests
```
