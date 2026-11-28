"""AI Engine - Deterministic Persian extraction enriched by Gemini/OpenAI/Claude providers."""

from typing import Any, Dict, Optional

from app.ai.llm_client import llm_client
from app.config import settings
from app.core.normalization import extract_signals_from_text
from app.services.ocr_service import ocr_service


class AIEngine:
    """Coordinates OCR/STT + deterministic Persian parsing + LLM enrichment."""

    async def process_evidence(self, evidence) -> Dict[str, Any]:
        """Process an evidence record: OCR/STT -> deterministic normalization -> LLM enrichment."""
        result: Dict[str, Any] = {
            "ocr_text": None,
            "transcript_text": None,
            "extracted_data": None,
            "extraction_confidence": 0.0,
            "detected_currency": "unknown",
            "normalized_amount_irr": None,
            "ai_model": "deterministic",
            "ai_version": settings.AI_LOGIC_VERSION,
            "status": "processed",
        }

        combined_parts: list[str] = []
        if evidence.description:
            combined_parts.append(evidence.description)
        if evidence.title:
            combined_parts.append(evidence.title)

        llm_vision_data: Optional[Dict[str, Any]] = None

        # Step 1: Extract text from file (PDF / Image / Voice)
        if evidence.file_path:
            ftype = (evidence.file_type or "").lower()
            if ftype in ("ogg", "oga", "mp3", "wav", "m4a", "opus"):
                transcript = await llm_client.transcribe_audio(evidence.file_path)
                if transcript:
                    result["transcript_text"] = transcript
                    combined_parts.append(transcript)
            else:
                text = await ocr_service.extract_text(evidence.file_path)
                if text:
                    result["ocr_text"] = text
                    combined_parts.append(text)
                if ftype in ("jpg", "jpeg", "png", "webp", "pdf") and (not text or len(text) < 20):
                    llm_vision_data = await llm_client.extract_image_financial_data(
                        evidence.file_path, caption=evidence.description or ""
                    )
                    if llm_vision_data and llm_vision_data.get("raw_ocr_text") and not result["ocr_text"]:
                        result["ocr_text"] = llm_vision_data["raw_ocr_text"]
                        combined_parts.append(llm_vision_data["raw_ocr_text"])

        combined_text = "\n".join(p for p in combined_parts if p).strip()
        if not combined_text and not llm_vision_data:
            result["status"] = "no_text"
            return result

        # Step 2: Deterministic Persian extraction (always runs first)
        signals = extract_signals_from_text(combined_text)
        extracted: Dict[str, Any] = {
            "normalized_text": signals.normalized_text,
            "amount_irr": signals.primary_amount_irr,
            "candidate_amounts_irr": signals.candidate_amounts_irr,
            "currency_unit": signals.detected_unit,
            "currency_ambiguous": signals.currency_ambiguous,
            "invoice_references": signals.invoice_references,
            "invoice_reference": signals.invoice_references[0] if signals.invoice_references else None,
            "tracking_numbers": signals.tracking_numbers,
            "tracking_number": signals.tracking_numbers[0] if signals.tracking_numbers else None,
            "contract_references": signals.contract_references,
            "contract_reference": signals.contract_references[0] if signals.contract_references else None,
            "dates": [d.isoformat() for d in signals.dates],
            "date_mentioned": signals.dates[0].isoformat() if signals.dates else None,
            "branch_hint": signals.branch_hint,
            "expense_category": signals.expense_category_hint,
            "vendor_name": signals.vendor_hint,
        }

        # Step 3: Enrich with LLM / Vision when configured
        llm_data = llm_vision_data
        if llm_data is None and combined_text:
            if evidence.evidence_type in ("invoice", "receipt"):
                llm_data = await llm_client.extract_invoice_data(combined_text)
            else:
                llm_data = await llm_client.extract_message_data(combined_text)

        if llm_data:
            result["ai_model"] = llm_client.last_model_used or llm_client.active_provider_name
            for key, val in llm_data.items():
                if val is not None and not extracted.get(key):
                    extracted[key] = val
            if extracted.get("amount_irr") is None and llm_data.get("total_amount"):
                try:
                    raw_amt = float(llm_data["total_amount"])
                    unit = str(llm_data.get("currency_unit") or "unknown").upper()
                    irr_val = raw_amt * 10.0 if unit == "TOMAN" else raw_amt
                    extracted["amount_irr"] = irr_val
                    extracted["candidate_amounts_irr"] = [irr_val, raw_amt * 10.0] if unit == "unknown" else [irr_val]
                except (TypeError, ValueError):
                    pass

        result["extracted_data"] = extracted
        result["detected_currency"] = extracted.get("currency_unit", "unknown")
        result["normalized_amount_irr"] = extracted.get("amount_irr")

        signal_hits = sum(
            [
                1 if extracted.get("amount_irr") else 0,
                1 if (extracted.get("invoice_reference") or extracted.get("tracking_number")) else 0,
                1 if (extracted.get("vendor_name") or extracted.get("party_name") or extracted.get("branch_hint")) else 0,
                1 if extracted.get("date_mentioned") else 0,
            ]
        )
        result["extraction_confidence"] = round(min(0.5 + signal_hits * 0.12, 0.98), 2) if combined_text or llm_data else 0.0
        return result

    async def classify_expense(self, description: str, amount: float) -> Dict[str, Any]:
        signals = extract_signals_from_text(description)
        llm_res = await llm_client.classify_expense(description, amount)
        return {
            "category": (llm_res or {}).get("category") or signals.expense_category_hint or "other",
            "cost_center": (llm_res or {}).get("cost_center"),
            "project": (llm_res or {}).get("project"),
            "branch_hint": signals.branch_hint,
            "ai_model": llm_client.last_model_used or "deterministic",
            "reasoning": (llm_res or {}).get("reasoning") or "طبقه‌بندی بر اساس تحلیل متن فارسی هزینه",
        }

    async def answer_question(self, question: str, context: str = "") -> Optional[str]:
        return await llm_client.answer_question(question, context)


ai_engine = AIEngine()
