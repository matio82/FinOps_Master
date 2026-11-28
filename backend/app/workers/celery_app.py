"""Celery application configuration."""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "hesabdar",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Tehran",
    enable_utc=True,
    beat_schedule={
        "scan-missing-payments-daily": {
            "task": "app.workers.tasks.scan_missing_payments_task",
            "schedule": 86400.0,
        }
    },
)
