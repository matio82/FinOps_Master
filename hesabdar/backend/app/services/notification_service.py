"""Notification service - Alerts for transactions, anomalies, and ERP sync failures."""

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


class NotificationService:
    """Manages company & user financial notifications."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def notify(
        self,
        company_id: Optional[uuid.UUID],
        notification_type: str,
        title: str,
        message: str,
        severity: str = "info",
        related_case_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
    ) -> Notification:
        notif = Notification(
            company_id=company_id,
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            related_case_id=related_case_id,
        )
        self.db.add(notif)
        await self.db.flush()
        return notif

    async def list_notifications(
        self,
        company_id: Optional[uuid.UUID] = None,
        unread_only: bool = False,
        limit: int = 50,
    ) -> tuple[list[Notification], int]:
        q = select(Notification)
        cq = select(func.count(Notification.id)).where(Notification.is_read.is_(False))
        if company_id:
            q = q.where(Notification.company_id == company_id)
            cq = cq.where(Notification.company_id == company_id)
        if unread_only:
            q = q.where(Notification.is_read.is_(False))

        unread_count = (await self.db.execute(cq)).scalar() or 0
        items = list(
            (await self.db.execute(q.order_by(Notification.created_at.desc()).limit(limit))).scalars().all()
        )
        return items, unread_count

    async def mark_read(self, notification_id: uuid.UUID) -> Optional[Notification]:
        notif = (await self.db.execute(select(Notification).where(Notification.id == notification_id))).scalar_one_or_none()
        if not notif:
            return None
        notif.is_read = True
        await self.db.flush()
        return notif
