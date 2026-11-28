"""Telegram Finance Account Webhook - Authorized intake with real file download & status replies."""

import uuid
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from loguru import logger
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.enums import EvidenceSource, EvidenceType
from app.core.security import decrypt_secret_dict
from app.database import get_db
from app.models.company import FinanceAccount
from app.services.evidence_service import EvidenceService

router = APIRouter(prefix="/webhooks/telegram", tags=["webhooks"])


class TelegramUpdate(BaseModel):
    update_id: int
    message: Optional[dict[str, Any]] = None


async def _download_telegram_file(bot_token: str, file_id: str, default_ext: str) -> Optional[dict[str, Any]]:
    """Fetch file metadata via Telegram Bot API getFile and download file bytes to UPLOAD_DIR."""
    if not bot_token or not file_id:
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            meta_resp = await http.get(
                f"https://api.telegram.org/bot{bot_token}/getFile",
                params={"file_id": file_id},
            )
            meta_resp.raise_for_status()
            meta = meta_resp.json()
            if not meta.get("ok") or not meta.get("result", {}).get("file_path"):
                return None

            tg_path = meta["result"]["file_path"]
            file_resp = await http.get(f"https://api.telegram.org/file/bot{bot_token}/{tg_path}")
            file_resp.raise_for_status()

            content = file_resp.content
            ext = Path(tg_path).suffix or default_ext
            upload_dir = Path(settings.UPLOAD_DIR)
            upload_dir.mkdir(parents=True, exist_ok=True)
            local_name = f"{uuid.uuid4().hex}{ext}"
            local_path = upload_dir / local_name
            local_path.write_bytes(content)

            return {
                "original_filename": Path(tg_path).name,
                "file_path": str(local_path),
                "file_type": ext.lstrip("."),
                "file_size": len(content),
            }
    except Exception as exc:
        logger.warning(f"Failed downloading Telegram file {file_id}: {exc}")
        return None


async def _send_telegram_reply(bot_token: str, chat_id: str, text: str) -> None:
    if not bot_token or not chat_id:
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as http:
            await http.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
            )
    except Exception as exc:
        logger.debug(f"Telegram reply failed: {exc}")


@router.post("/{bot_identifier}")
async def receive_telegram_update(
    bot_identifier: str,
    payload: TelegramUpdate,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Receive messages, photos, documents, and voice notes sent to an authorized Finance Account."""
    if settings.TELEGRAM_WEBHOOK_SECRET and x_telegram_bot_api_secret_token != settings.TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    if not payload.message:
        return {"ok": True, "ignored": "no_message"}

    fa = (
        await db.execute(
            select(FinanceAccount).where(
                FinanceAccount.channel_type == EvidenceSource.TELEGRAM.value,
                FinanceAccount.account_identifier == bot_identifier,
                FinanceAccount.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()

    if not fa or not fa.is_authorized:
        raise HTTPException(status_code=403, detail="Unauthorized finance account")

    msg = payload.message
    sender = msg.get("from", {})
    chat = msg.get("chat", {})
    sender_id = str(sender.get("id", ""))
    chat_id = str(chat.get("id", ""))

    if fa.allowed_senders:
        allowed_set = {str(s) for s in fa.allowed_senders}
        if sender_id not in allowed_set and chat_id not in allowed_set:
            return {"ok": False, "ignored": "sender_not_in_allowlist"}

    text = msg.get("text") or msg.get("caption") or ""
    photos = msg.get("photo") or []
    document = msg.get("document")
    voice = msg.get("voice") or msg.get("audio")

    fa_secrets = decrypt_secret_dict(fa.config_json)
    bot_token = fa_secrets.get("bot_token") or settings.TELEGRAM_BOT_TOKEN

    downloaded: Optional[dict[str, Any]] = None
    mime_type: Optional[str] = None

    if voice:
        ev_type = EvidenceType.VOICE.value
        mime_type = voice.get("mime_type") or "audio/ogg"
        downloaded = await _download_telegram_file(bot_token, voice.get("file_id", ""), ".ogg")
    elif photos:
        ev_type = EvidenceType.RECEIPT.value
        mime_type = "image/jpeg"
        best_photo = photos[-1]
        downloaded = await _download_telegram_file(bot_token, best_photo.get("file_id", ""), ".jpg")
    elif document:
        ev_type = EvidenceType.RECEIPT.value
        mime_type = document.get("mime_type")
        ext = Path(document.get("file_name") or "").suffix or ".pdf"
        downloaded = await _download_telegram_file(bot_token, document.get("file_id", ""), ext)
    else:
        ev_type = EvidenceType.MESSAGE.value

    sender_name = " ".join(filter(None, [sender.get("first_name"), sender.get("last_name")])) or sender.get("username")
    create_expense = ev_type in (EvidenceType.RECEIPT.value, EvidenceType.VOICE.value)

    ev = await EvidenceService(db).create_evidence(
        company_id=fa.company_id,
        finance_account_id=fa.id,
        evidence_type=ev_type,
        source=EvidenceSource.TELEGRAM.value,
        source_ref=f"{chat_id}:{msg.get('message_id')}",
        title=f"پیام تلگرام از {sender_name or sender_id}",
        description=text,
        sender_name=sender_name,
        create_expense_case=create_expense,
        original_filename=downloaded["original_filename"] if downloaded else None,
        file_path=downloaded["file_path"] if downloaded else None,
        file_type=downloaded["file_type"] if downloaded else None,
        file_size=downloaded["file_size"] if downloaded else None,
        mime_type=mime_type,
    )

    if bot_token and chat_id:
        reply_txt = (
            "مدرک شما دریافت و در سیستم مالی ثبت شد."
            + (f"\nشماره پرونده: {ev.financial_case_id}" if ev.financial_case_id else "")
        )
        await _send_telegram_reply(bot_token, chat_id, reply_txt)

    return {
        "ok": True,
        "evidence_id": str(ev.id),
        "financial_case_id": str(ev.financial_case_id) if ev.financial_case_id else None,
        "file_downloaded": downloaded is not None,
        "extracted_data": ev.extracted_data,
    }
