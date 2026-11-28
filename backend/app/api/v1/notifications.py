"""Notifications API endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, resolve_company_scope
from app.database import get_db
from app.models.user import User
from app.services.notification_service import NotificationService

router = APIRouter()


@router.get("")
async def list_notifications(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cid = resolve_company_scope(current_user, None)
    items, unread_count = await NotificationService(db).list_notifications(
        company_id=cid, unread_only=unread_only, limit=limit
    )
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": str(n.id),
                "notification_type": n.notification_type,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "related_case_id": str(n.related_case_id) if n.related_case_id else None,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ],
    }


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notif = await NotificationService(db).mark_read(notification_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    resolve_company_scope(current_user, notif.company_id)
    return {"ok": True, "id": str(notif.id)}
