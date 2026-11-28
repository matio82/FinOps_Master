"""Evidence service - Authorized ingestion, SHA-256 hash dedupe, OCR/LLM extraction, and manual correction."""

import hashlib
import uuid
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.engine import ai_engine
from app.config import settings
from app.core.enums import CaseOriginType, CaseStatus, ExceptionType, PartyType, SeverityLevel
from app.core.normalization import normalize_persian_name
from app.models.company import Branch, FinanceAccount
from app.models.evidence import Evidence
from app.models.party import Party
from app.services.case_service import CaseService
from app.services.exception_service import ExceptionService


class EvidenceService:
    """Manages authorized evidence records, SHA-256 deduplication, extraction, and accountant corrections."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.case_service = CaseService(db)
        self.exception_service = ExceptionService(db)

    async def create_evidence(
        self,
        evidence_type: str,
        source: str,
        company_id: Optional[uuid.UUID] = None,
        financial_case_id: Optional[str | uuid.UUID] = None,
        finance_account_id: Optional[str | uuid.UUID] = None,
        source_ref: Optional[str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        sender_name: Optional[str] = None,
        sender_phone: Optional[str] = None,
        submitted_by: Optional[uuid.UUID] = None,
        original_filename: Optional[str] = None,
        file_path: Optional[str] = None,
        file_hash: Optional[str] = None,
        file_type: Optional[str] = None,
        file_size: Optional[int] = None,
        mime_type: Optional[str] = None,
        run_ai: bool = True,
        create_expense_case: bool = False,
        branch_name: Optional[str] = None,
        cost_center_id: Optional[uuid.UUID] = None,
        project_id: Optional[uuid.UUID] = None,
    ) -> Evidence:
        case_uuid = (
            financial_case_id
            if isinstance(financial_case_id, uuid.UUID)
            else (uuid.UUID(financial_case_id) if financial_case_id else None)
        )
        fa_uuid = (
            finance_account_id
            if isinstance(finance_account_id, uuid.UUID)
            else (uuid.UUID(finance_account_id) if finance_account_id else None)
        )

        # Idempotent dedupe by (company_id, file_hash)
        if file_hash:
            dup_q = select(Evidence).where(Evidence.file_hash == file_hash)
            if company_id:
                dup_q = dup_q.where(Evidence.company_id == company_id)
            dup = (await self.db.execute(dup_q)).scalar_one_or_none()
            if dup:
                if case_uuid and dup.financial_case_id is None:
                    dup.financial_case_id = case_uuid
                    await self.db.flush()
                return dup

        is_authorized = True
        if fa_uuid:
            fa_res = await self.db.execute(select(FinanceAccount).where(FinanceAccount.id == fa_uuid))
            fa = fa_res.scalar_one_or_none()
            if not fa or not fa.is_authorized or not fa.is_active:
                is_authorized = False
            elif company_id is None:
                company_id = fa.company_id

        evidence = Evidence(
            company_id=company_id,
            financial_case_id=case_uuid,
            finance_account_id=fa_uuid,
            evidence_type=evidence_type,
            source=source,
            source_ref=source_ref,
            is_authorized_source=is_authorized,
            title=title,
            description=description,
            sender_name=sender_name,
            sender_phone=sender_phone,
            submitted_by=submitted_by,
            original_filename=original_filename,
            file_path=file_path,
            file_hash=file_hash,
            file_type=file_type,
            file_size=file_size,
            mime_type=mime_type,
            status="received" if is_authorized else "unauthorized",
        )
        self.db.add(evidence)
        await self.db.flush()

        if not is_authorized:
            await self.exception_service.create_exception(
                exception_type=ExceptionType.UNAUTHORIZED_SOURCE.value,
                description="مدرک از یک کانال غیرمجاز یا غیرفعال ارسال شده است.",
                company_id=company_id,
                financial_case_id=case_uuid,
                severity=SeverityLevel.HIGH.value,
                priority=4,
            )
            return evidence

        if run_ai:
            ai_result = await ai_engine.process_evidence(evidence)
            evidence.ocr_text = ai_result.get("ocr_text")
            evidence.transcript_text = ai_result.get("transcript_text")
            evidence.extracted_data = ai_result.get("extracted_data")
            evidence.extraction_confidence = ai_result.get("extraction_confidence")
            evidence.ai_model = ai_result.get("ai_model")
            evidence.detected_currency = ai_result.get("detected_currency")
            evidence.normalized_amount_irr = ai_result.get("normalized_amount_irr")
            evidence.status = ai_result.get("status", "processed")
            await self.db.flush()

        if create_expense_case and case_uuid is None:
            extracted = evidence.extracted_data or {}
            amount_irr = extracted.get("amount_irr")
            exp_cat = extracted.get("expense_category")
            if not exp_cat and (description or evidence.ocr_text):
                cls_res = await ai_engine.classify_expense(
                    f"{description or ''} {evidence.ocr_text or ''}".strip(),
                    float(amount_irr or 0.0),
                )
                exp_cat = cls_res.get("category")

            resolved_branch_id = None
            b_hint = branch_name or extracted.get("branch_hint") or extracted.get("branch_name")
            if b_hint and company_id:
                b_res = await self.db.execute(
                    select(Branch).where(Branch.company_id == company_id, Branch.name.ilike(f"%{b_hint}%"))
                )
                br = b_res.scalar_one_or_none()
                if br:
                    resolved_branch_id = br.id

            vendor_id = None
            v_name = extracted.get("vendor_name") or extracted.get("party_name")
            if v_name:
                norm_v = normalize_persian_name(v_name)
                p_q = select(Party).where(Party.normalized_name == norm_v)
                if company_id:
                    p_q = p_q.where(Party.company_id == company_id)
                vendor = (await self.db.execute(p_q)).scalar_one_or_none()
                if not vendor:
                    vendor = Party(
                        company_id=company_id,
                        name=v_name,
                        normalized_name=norm_v,
                        type=PartyType.VENDOR.value,
                        is_verified_vendor=False,
                    )
                    self.db.add(vendor)
                    await self.db.flush()
                vendor_id = vendor.id

            new_case = await self.case_service.create_case(
                company_id=company_id,
                origin_type=CaseOriginType.EMPLOYEE_EXPENSE.value,
                amount=float(amount_irr) if amount_irr is not None else None,
                direction="outbound",
                description=description or title or extracted.get("description"),
                status=CaseStatus.PENDING_APPROVAL.value,
                branch_id=resolved_branch_id,
                cost_center_id=cost_center_id,
                project_id=project_id,
                expense_category=exp_cat,
                submitted_by=submitted_by,
                matched_party_id=vendor_id,
            )
            evidence.financial_case_id = new_case.id
            await self.db.flush()

            vendor_obj = None
            if vendor_id:
                vendor_obj = (await self.db.execute(select(Party).where(Party.id == vendor_id))).scalar_one_or_none()
            await self.exception_service.evaluate_case_controls(
                case=new_case,
                evidence_items=[evidence],
                candidate_invoices=[],
                best_invoice=None,
                party=vendor_obj,
                confidence_score=75.0 if amount_irr else 40.0,
                currency_ambiguous=bool(extracted.get("currency_ambiguous")),
            )

        return evidence

    async def save_upload(self, file, evidence_type: str, source: str = "upload", **kwargs) -> Evidence:
        """Validate file type/size, compute SHA-256 hash for dedupe, and run extraction."""
        allowed_exts = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".txt", ".csv", ".ogg", ".mp3", ".wav", ".m4a"}
        ext = Path(file.filename).suffix.lower() if file.filename else ""
        if ext and ext not in allowed_exts:
            raise ValueError(f"Unsupported file extension: {ext}")

        content = await file.read()
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise ValueError(f"File exceeds {settings.MAX_UPLOAD_SIZE_MB}MB upload limit")

        file_hash = hashlib.sha256(content).hexdigest()

        # Check duplicate hash BEFORE writing another copy to disk
        company_id = kwargs.get("company_id")
        dup_q = select(Evidence).where(Evidence.file_hash == file_hash)
        if company_id:
            dup_q = dup_q.where(Evidence.company_id == company_id)
        dup = (await self.db.execute(dup_q)).scalar_one_or_none()
        if dup:
            case_id = kwargs.get("financial_case_id")
            if case_id and dup.financial_case_id is None:
                dup.financial_case_id = case_id if isinstance(case_id, uuid.UUID) else uuid.UUID(case_id)
                await self.db.flush()
            return dup

        upload_dir = Path(settings.UPLOAD_DIR)
        upload_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}{ext}"
        file_path = upload_dir / filename
        file_path.write_bytes(content)

        return await self.create_evidence(
            evidence_type=evidence_type,
            source=source,
            original_filename=file.filename,
            file_path=str(file_path),
            file_hash=file_hash,
            file_type=ext.lstrip("."),
            file_size=len(content),
            mime_type=file.content_type,
            **kwargs,
        )

    async def correct_evidence(
        self,
        evidence_id: uuid.UUID,
        updates: dict[str, Any],
        user_id: Optional[uuid.UUID] = None,
    ) -> Optional[Evidence]:
        """Manually correct extracted fields while keeping raw ocr_text/transcript_text immutable."""
        ev = await self.get_evidence(evidence_id)
        if not ev:
            return None

        old_snap = {
            "extracted_data": ev.extracted_data,
            "normalized_amount_irr": float(ev.normalized_amount_irr) if ev.normalized_amount_irr is not None else None,
            "detected_currency": ev.detected_currency,
            "is_verified": ev.is_verified,
        }

        if updates.get("extracted_data") is not None:
            merged = dict(ev.extracted_data or {})
            merged.update(updates["extracted_data"])
            ev.extracted_data = merged
        if updates.get("normalized_amount_irr") is not None:
            ev.normalized_amount_irr = updates["normalized_amount_irr"]
            merged = dict(ev.extracted_data or {})
            merged["amount_irr"] = updates["normalized_amount_irr"]
            merged["candidate_amounts_irr"] = [updates["normalized_amount_irr"]]
            ev.extracted_data = merged
        if updates.get("detected_currency") is not None:
            ev.detected_currency = updates["detected_currency"]
        if updates.get("is_verified") is not None:
            ev.is_verified = updates["is_verified"]

        await self.db.flush()

        await self.case_service.log_action(
            case_id=ev.financial_case_id,
            company_id=ev.company_id,
            entity_type="evidence",
            entity_id=str(ev.id),
            action="evidence_corrected",
            actor_type="user",
            user_id=user_id,
            old_value=old_snap,
            new_value={
                "extracted_data": ev.extracted_data,
                "normalized_amount_irr": float(ev.normalized_amount_irr) if ev.normalized_amount_irr is not None else None,
                "detected_currency": ev.detected_currency,
                "is_verified": ev.is_verified,
            },
            reasoning=updates.get("correction_note") or "اصلاح دستی داده‌های استخراج‌شده با حفظ متن خام OCR",
        )
        return ev

    async def get_evidence(self, evidence_id: uuid.UUID) -> Optional[Evidence]:
        result = await self.db.execute(select(Evidence).where(Evidence.id == evidence_id))
        return result.scalar_one_or_none()

    async def list_evidence(
        self,
        company_id: Optional[uuid.UUID] = None,
        financial_case_id: Optional[str | uuid.UUID] = None,
        evidence_type: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Evidence], int]:
        query = select(Evidence)
        count_query = select(func.count(Evidence.id))

        if company_id:
            query = query.where(Evidence.company_id == company_id)
            count_query = count_query.where(Evidence.company_id == company_id)
        if financial_case_id:
            cid = financial_case_id if isinstance(financial_case_id, uuid.UUID) else uuid.UUID(financial_case_id)
            query = query.where(Evidence.financial_case_id == cid)
            count_query = count_query.where(Evidence.financial_case_id == cid)
        if evidence_type:
            query = query.where(Evidence.evidence_type == evidence_type)
            count_query = count_query.where(Evidence.evidence_type == evidence_type)
        if source:
            query = query.where(Evidence.source == source)
            count_query = count_query.where(Evidence.source == source)

        total = (await self.db.execute(count_query)).scalar() or 0
        result = await self.db.execute(query.order_by(Evidence.created_at.desc()).offset(offset).limit(limit))
        return list(result.scalars().all()), total

    async def attach_to_case(self, evidence_id: uuid.UUID, case_id: uuid.UUID) -> Optional[Evidence]:
        evidence = await self.get_evidence(evidence_id)
        if evidence:
            evidence.financial_case_id = case_id
            await self.db.flush()
        return evidence
