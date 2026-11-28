"""Async background Celery tasks for evidence OCR, matching, and exception sweeps."""

import asyncio
import uuid

from sqlalchemy import select

from app.database import async_session
from app.models.financial_case import FinancialCase
from app.services.exception_service import ExceptionService
from app.services.matching_service import MatchingEngine
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.match_case_task")
def match_case_task(case_id: str):
    """Run Evidence-first matching asynchronously for a FinancialCase."""

    async def _run():
        async with async_session() as db:
            case = (
                await db.execute(select(FinancialCase).where(FinancialCase.id == uuid.UUID(case_id)))
            ).scalar_one_or_none()
            if not case:
                return {"status": "not_found"}
            res = await MatchingEngine(db).match_case(case)
            await db.commit()
            return {"status": res["status"], "confidence": res["confidence_score"]}

    return asyncio.run(_run())


@celery_app.task(name="app.workers.tasks.scan_missing_payments_task")
def scan_missing_payments_task():
    """Periodic task flagging employee receipts without matching bank transactions."""

    async def _run():
        async with async_session() as db:
            created = await ExceptionService(db).flag_stale_missing_payments()
            await db.commit()
            return {"flagged": len(created)}

    return asyncio.run(_run())
