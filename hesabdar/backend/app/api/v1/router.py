"""API v1 router - aggregates auth and all financial operations modules."""

from fastapi import APIRouter

from app.api.v1 import (
    accounting,
    auth,
    cases,
    companies,
    dashboard,
    evidence,
    exceptions,
    invoices,
    matching,
    notifications,
    parties,
    transactions,
)

router = APIRouter(prefix="/api/v1")

router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(companies.router, prefix="/org", tags=["organization"])
router.include_router(transactions.router, prefix="/transactions", tags=["transactions"])
router.include_router(cases.router, prefix="/cases", tags=["cases"])
router.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
router.include_router(parties.router, prefix="/parties", tags=["parties"])
router.include_router(invoices.router, prefix="/invoices", tags=["invoices"])
router.include_router(accounting.router, prefix="/accounting", tags=["accounting"])
router.include_router(matching.router, prefix="/matching", tags=["matching"])
router.include_router(exceptions.router, prefix="/exceptions", tags=["exceptions"])
router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
