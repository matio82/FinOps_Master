"""Provider-based LLM client supporting Google Gemini, OpenAI, and Anthropic Claude."""

import base64
import json
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from loguru import logger

from app.config import settings


class LLMClient:
    """Interchangeable AI client supporting Gemini (REST), OpenAI, and Claude with offline safety."""

    def __init__(self):
        self._openai_client = None
        self._claude_client = None
        self.last_model_used: Optional[str] = None

    @property
    def is_configured(self) -> bool:
        return bool(settings.GEMINI_API_KEY or settings.OPENAI_API_KEY or settings.CLAUDE_API_KEY)

    @property
    def active_provider_name(self) -> str:
        for p in [x.strip().lower() for x in settings.AI_PROVIDER_ORDER.split(",")]:
            if p == "gemini" and settings.GEMINI_API_KEY:
                return f"gemini:{settings.GEMINI_MODEL}"
            if p == "openai" and settings.OPENAI_API_KEY:
                return f"openai:{settings.LLM_MODEL}"
            if p == "claude" and settings.CLAUDE_API_KEY:
                return f"claude:{settings.CLAUDE_MODEL}"
        return "deterministic-offline"

    @property
    def openai_client(self):
        if self._openai_client is None and settings.OPENAI_API_KEY:
            from openai import AsyncOpenAI

            kwargs: dict[str, Any] = {"api_key": settings.OPENAI_API_KEY}
            if settings.OPENAI_BASE_URL:
                kwargs["base_url"] = settings.OPENAI_BASE_URL
            self._openai_client = AsyncOpenAI(**kwargs)
        return self._openai_client

    @property
    def claude_client(self):
        if self._claude_client is None and settings.CLAUDE_API_KEY:
            import anthropic

            self._claude_client = anthropic.AsyncAnthropic(api_key=settings.CLAUDE_API_KEY)
        return self._claude_client

    async def extract_invoice_data(self, text: str) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None

        prompt = f"""You are a Persian/English financial data extraction system. Extract structured data from this invoice or receipt.
Convert any Persian/Arabic digits to Western digits. Preserve the stated currency unit explicitly.

Text:
{text}

Return ONLY a valid JSON object:
{{
    "invoice_number": "string or null",
    "date": "YYYY-MM-DD (Gregorian) or null",
    "jalali_date": "YYYY/MM/DD or null",
    "vendor_name": "string or null",
    "vendor_phone": "string or null",
    "total_amount": "number or null",
    "currency_unit": "IRR or TOMAN or unknown",
    "tax_amount": "number or null",
    "tracking_number": "string or null",
    "branch_name": "string or null",
    "expense_category": "office_supplies|travel|salary|utilities|marketing|rent|equipment|services|inventory|tax_fees|other|null",
    "items": [{{"name": "string", "quantity": number, "unit_price": number, "total": number}}] or null,
    "description": "brief summary in Persian"
}}"""
        return await self._call_llm(prompt, expect_json=True)

    async def extract_image_financial_data(self, file_path: str, caption: str = "") -> Optional[Dict[str, Any]]:
        """Extract structured receipt/invoice fields from an image or PDF via Gemini or OpenAI Vision."""
        path = Path(file_path)
        if not path.exists():
            return None

        suffix = path.suffix.lower()
        mime_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
        }
        mime = mime_map.get(suffix, "image/jpeg")
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")

        prompt = (
            "Extract all financial fields from this Persian/English receipt, invoice, or bank slip. "
            f"Employee note: {caption}\n"
            "Return ONLY valid JSON with keys: invoice_number, date, jalali_date, vendor_name, "
            "vendor_phone, total_amount, currency_unit (IRR|TOMAN|unknown), tracking_number, "
            "branch_name, expense_category, items, description, raw_ocr_text."
        )

        # Prefer Gemini multimodal if configured (supports both images and PDFs natively)
        if settings.GEMINI_API_KEY:
            res = await self._call_gemini_parts(
                parts=[
                    {"text": prompt},
                    {"inlineData": {"mimeType": mime, "data": b64}},
                ],
                expect_json=True,
            )
            if res is not None:
                return res

        if self.openai_client and mime.startswith("image/"):
            try:
                response = await self.openai_client.chat.completions.create(
                    model=settings.LLM_MODEL,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                            ],
                        }
                    ],
                    temperature=0.1,
                    max_tokens=2000,
                    response_format={"type": "json_object"},
                )
                self.last_model_used = f"openai:{settings.LLM_MODEL}"
                return json.loads(response.choices[0].message.content)
            except Exception as e:
                logger.error(f"OpenAI Vision extraction failed: {e}")

        return None

    async def transcribe_audio(self, file_path: str) -> Optional[str]:
        """Transcribe a Persian/English voice note via Gemini Audio or OpenAI Whisper."""
        path = Path(file_path)
        if not path.exists():
            return None

        if settings.GEMINI_API_KEY:
            ext = path.suffix.lower()
            mime_map = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4"}
            mime = mime_map.get(ext, "audio/ogg")
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            text = await self._call_gemini_parts(
                parts=[
                    {"text": "Transcribe this Persian/English financial voice message accurately in plain text."},
                    {"inlineData": {"mimeType": mime, "data": b64}},
                ],
                expect_json=False,
            )
            if text:
                return str(text).strip()

        if self.openai_client:
            try:
                with path.open("rb") as audio_file:
                    resp = await self.openai_client.audio.transcriptions.create(
                        model=settings.WHISPER_MODEL,
                        file=audio_file,
                        language="fa",
                    )
                self.last_model_used = f"openai:{settings.WHISPER_MODEL}"
                return getattr(resp, "text", None)
            except Exception as e:
                logger.error(f"Whisper audio transcription failed: {e}")
        return None

    async def extract_message_data(self, text: str) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None

        prompt = f"""You are a Persian financial evidence analyzer. Extract structured financial facts from this message without guessing unstated facts.

Message:
{text}

Return ONLY a valid JSON object:
{{
    "amount": "number or null",
    "currency_unit": "IRR or TOMAN or unknown",
    "invoice_reference": "string or null",
    "contract_reference": "string or null",
    "tracking_number": "string or null",
    "party_name": "string or null",
    "branch_name": "string or null",
    "expense_category": "string or null",
    "description": "string or null",
    "type": "customer_payment|vendor_expense|payment_request|inquiry|other",
    "date_mentioned": "YYYY-MM-DD or null"
}}"""
        return await self._call_llm(prompt, expect_json=True)

    async def classify_expense(self, text: str, amount: float) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None

        prompt = f"""Classify this company expense in Iran:
Description: {text}
Amount (IRR): {amount:,.0f}

Return ONLY a JSON object:
{{
    "category": "one of: office_supplies, travel, salary, utilities, marketing, rent, equipment, services, inventory, tax_fees, other",
    "cost_center": "string or null",
    "project": "string or null",
    "reasoning": "brief Persian explanation"
}}"""
        return await self._call_llm(prompt, expect_json=True)

    async def answer_question(self, question: str, context: str = "") -> Optional[str]:
        if not self.is_configured:
            return None

        prompt = f"""You are a senior Persian financial analyst assistant.
Answer ONLY using the verified financial data in Context below. Do not invent numbers.

Context:
{context}

Question: {question}

Provide a clear, concise, factual answer in Persian (Farsi) citing exact figures from the Context."""
        return await self._call_llm(prompt, expect_json=False)

    async def _call_gemini_parts(self, parts: list[dict[str, Any]], expect_json: bool = False) -> Any:
        if not settings.GEMINI_API_KEY:
            return None

        models_to_try = [settings.GEMINI_MODEL]
        if settings.GEMINI_MODEL != "gemini-flash-lite-latest":
            models_to_try.append("gemini-flash-lite-latest")

        gen_cfg: dict[str, Any] = {"temperature": 0.1, "maxOutputTokens": 2000}
        if expect_json:
            gen_cfg["responseMimeType"] = "application/json"

        payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": gen_cfg}

        async with httpx.AsyncClient(timeout=45.0) as client:
            for model in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                try:
                    resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
                    if resp.status_code == 404:
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        continue
                    res_parts = candidates[0].get("content", {}).get("parts", [])
                    text = "".join(p.get("text", "") for p in res_parts).strip()
                    if not text:
                        continue
                    self.last_model_used = f"gemini:{model}"
                    if expect_json:
                        return _parse_json_safe(text)
                    return text
                except Exception as exc:
                    logger.warning(f"Gemini call on {model} failed: {exc}")
                    continue
        return None

    async def _call_llm(self, prompt: str, expect_json: bool = False) -> Any:
        providers = [p.strip().lower() for p in settings.AI_PROVIDER_ORDER.split(",") if p.strip()]
        for provider in providers:
            if provider == "gemini" and settings.GEMINI_API_KEY:
                res = await self._call_gemini_parts([{"text": prompt}], expect_json=expect_json)
                if res is not None:
                    return res

            elif provider == "openai" and self.openai_client:
                try:
                    response = await self.openai_client.chat.completions.create(
                        model=settings.LLM_MODEL,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.1,
                        max_tokens=2000,
                        response_format={"type": "json_object"} if expect_json else None,
                    )
                    content = response.choices[0].message.content or ""
                    self.last_model_used = f"openai:{settings.LLM_MODEL}"
                    return _parse_json_safe(content) if expect_json else content
                except Exception as exc:
                    logger.warning(f"OpenAI call failed: {exc}")

            elif provider == "claude" and self.claude_client:
                try:
                    response = await self.claude_client.messages.create(
                        model=settings.CLAUDE_MODEL,
                        max_tokens=2000,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.1,
                    )
                    content = response.content[0].text
                    self.last_model_used = f"claude:{settings.CLAUDE_MODEL}"
                    return _parse_json_safe(content) if expect_json else content
                except Exception as exc:
                    logger.warning(f"Claude call failed: {exc}")

        return None


def _parse_json_safe(content: str) -> Optional[dict[str, Any]]:
    text = content.strip()
    if text.startswith("```"):
        chunks = text.split("```")
        if len(chunks) >= 2:
            text = chunks[1]
            if text.startswith("json"):
                text = text[4:]
    return json.loads(text.strip())


llm_client = LLMClient()
