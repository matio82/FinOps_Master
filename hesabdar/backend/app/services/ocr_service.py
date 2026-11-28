"""OCR Service - Extract text from images and PDFs with Persian/English support."""

from pathlib import Path
from typing import Optional

from loguru import logger

from app.config import settings


class OCRService:
    """Extracts text from images and PDFs using PyMuPDF, PaddleOCR (fa/en), or Tesseract (fas+eng)."""

    def __init__(self, engine: str = "auto"):
        self.engine = engine or settings.OCR_ENGINE
        self._paddle = None
        self._paddle_unavailable = False
        self._tesseract = None
        self._tesseract_unavailable = False

    def _init_paddleocr(self):
        if self._paddle is not None or self._paddle_unavailable:
            return
        try:
            from paddleocr import PaddleOCR

            # Use Arabic/Persian script support when available, fallback to English
            for lang in ("fa", "ar", "en"):
                try:
                    self._paddle = PaddleOCR(use_angle_cls=True, lang=lang, use_gpu=False)
                    logger.info(f"PaddleOCR initialized with lang={lang}")
                    return
                except Exception:
                    continue
            self._paddle_unavailable = True
        except ImportError:
            logger.debug("PaddleOCR not installed; falling back to Tesseract/Vision")
            self._paddle_unavailable = True

    def _init_tesseract(self):
        if self._tesseract is not None or self._tesseract_unavailable:
            return
        try:
            import pytesseract

            self._tesseract = pytesseract
            logger.info("Tesseract initialized")
        except ImportError:
            logger.debug("pytesseract not installed")
            self._tesseract_unavailable = True

    async def extract_text(self, file_path: str) -> Optional[str]:
        """Extract text from an image or PDF file."""
        path = Path(file_path)
        if not path.exists():
            logger.error(f"File not found: {file_path}")
            return None

        if path.suffix.lower() == ".pdf":
            return await self.extract_from_pdf(str(path))

        if path.suffix.lower() in (".txt", ".csv", ".json"):
            return path.read_text(encoding="utf-8", errors="ignore")

        if self.engine in ("auto", "paddleocr"):
            text = await self._extract_with_paddle(str(path))
            if text:
                return text

        return await self._extract_with_tesseract(str(path))

    async def _extract_with_paddle(self, file_path: str) -> Optional[str]:
        try:
            self._init_paddleocr()
            if self._paddle is None:
                return None

            result = self._paddle.ocr(file_path, cls=True)
            if not result or not result[0]:
                return None

            texts = [line[1][0] for line in result[0] if line and len(line) > 1 and line[1]]
            return "\n".join(texts).strip() or None
        except Exception as e:
            logger.warning(f"PaddleOCR failed on {file_path}: {e}")
            return None

    async def _extract_with_tesseract(self, file_path: str) -> Optional[str]:
        try:
            self._init_tesseract()
            if self._tesseract is None:
                return None

            from PIL import Image

            img = Image.open(file_path)
            for lang in ("fas+eng", "eng"):
                try:
                    text = self._tesseract.image_to_string(img, lang=lang)
                    if text and text.strip():
                        return text.strip()
                except Exception:
                    continue
            return None
        except Exception as e:
            logger.warning(f"Tesseract failed on {file_path}: {e}")
            return None

    async def extract_from_pdf(self, pdf_path: str) -> Optional[str]:
        """Extract text from digital PDFs via PyMuPDF, with image OCR fallback for scanned PDFs."""
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(pdf_path)
            texts: list[str] = []
            for page in doc:
                page_text = page.get_text().strip()
                if page_text:
                    texts.append(page_text)
                else:
                    # Scanned page: render to temporary image and run OCR if available
                    pix = page.get_pixmap(dpi=200)
                    img_path = Path(pdf_path).with_suffix(f".page{page.number}.png")
                    try:
                        pix.save(str(img_path))
                        ocr_text = await self._extract_with_paddle(str(img_path)) or await self._extract_with_tesseract(str(img_path))
                        if ocr_text:
                            texts.append(ocr_text)
                    finally:
                        if img_path.exists():
                            img_path.unlink(missing_ok=True)
            doc.close()
            combined = "\n".join(texts).strip()
            return combined or None
        except ImportError:
            logger.warning("PyMuPDF not available for PDF extraction")
            return None
        except Exception as e:
            logger.error(f"PDF extraction failed on {pdf_path}: {e}")
            return None


ocr_service = OCRService()
