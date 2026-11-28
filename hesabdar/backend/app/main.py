"""FastAPI application entry point for FinOps (Hesabdar)."""

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.llm_client import llm_client
from app.api.v1.router import router as api_v1_router
from app.api.webhooks.telegram import router as telegram_webhook_router
from app.config import settings
from app.database import close_db, init_db

_AUTH_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_AUTH_MAX_REQUESTS_PER_MIN = 120


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    yield
    await close_db()


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.APP_NAME} - Financial Operating Layer",
        description="Evidence-first intelligent financial operations, matching, and audit engine.",
        version="0.2.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        if request.url.path.startswith("/api/v1/auth/"):
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            bucket = _AUTH_RATE_BUCKETS[client_ip]
            while bucket and now - bucket[0] > 60.0:
                bucket.popleft()
            if len(bucket) >= _AUTH_MAX_REQUESTS_PER_MIN:
                return JSONResponse(status_code=429, content={"detail": "تعداد درخواست‌های احراز هویت بیش از حد مجاز است."})
            bucket.append(now)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(api_v1_router)
    app.include_router(telegram_webhook_router)

    @app.get("/health", tags=["health"])
    async def healthcheck():
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "env": settings.APP_ENV,
            "ai_provider": llm_client.active_provider_name,
            "ai_version": settings.AI_LOGIC_VERSION,
        }

    return app


app = create_app()
