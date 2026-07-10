"""
OCR service backed by Tesseract (via pytesseract).

Used for:
  - image uploads (png/jpg/...)
  - scanned PDF pages that contain no extractable text layer

Tesseract must be installed on the host OS. If it is missing, OCR calls raise
`OCRUnavailable` and the document processor degrades gracefully.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from app.config import get_settings

if TYPE_CHECKING:  # Pillow is imported lazily so text-only paths don't require it.
    from PIL import Image

settings = get_settings()


class OCRUnavailable(RuntimeError):
    """Raised when the Tesseract binary is not installed/available."""


def _get_tesseract():
    """Import pytesseract lazily and verify the binary is reachable."""
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover
        raise OCRUnavailable("pytesseract is not installed.") from exc

    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:  # noqa: BLE001 - any failure means no usable binary
        raise OCRUnavailable(
            "The Tesseract OCR binary was not found. Install it and ensure it "
            "is on PATH (macOS: `brew install tesseract`, "
            "Debian/Ubuntu: `apt-get install tesseract-ocr`, "
            "Windows: install the UB-Mannheim build)."
        ) from exc
    return pytesseract


def image_bytes_to_text(data: bytes) -> str:
    """Run OCR on raw image bytes and return the extracted text."""
    from PIL import Image  # lazy import: only needed when OCR actually runs

    pytesseract = _get_tesseract()
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB")
        return pytesseract.image_to_string(img, lang=settings.ocr_languages).strip()


def pil_image_to_text(img: "Image.Image") -> str:
    """Run OCR on an already-opened PIL image."""
    pytesseract = _get_tesseract()
    return pytesseract.image_to_string(
        img.convert("RGB"), lang=settings.ocr_languages
    ).strip()


def is_available() -> bool:
    """Return True if OCR can be performed on this host."""
    try:
        _get_tesseract()
        return True
    except OCRUnavailable:
        return False
