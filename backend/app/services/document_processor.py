"""
Document text extraction and intelligent chunking.

Supported types: PDF, DOCX, TXT, Markdown, CSV, JSON, and images.

Extraction returns a list of `(page_number, text)` pages:
  - PDFs preserve real page numbers (and OCR scanned pages automatically).
  - Non-paginated formats return a single page (page number = 1).

Chunking is paragraph/sentence-aware with configurable size + overlap, and each
resulting chunk keeps the page it came from for citation purposes.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings
from app.services import ocr_service

settings = get_settings()

# Minimum characters of native text on a PDF page before we consider it a real
# text layer. Below this we assume the page is scanned and fall back to OCR.
_MIN_NATIVE_TEXT = 20


@dataclass
class Page:
    number: int
    text: str


@dataclass
class ChunkData:
    index: int
    page: int | None
    content: str


@dataclass
class ExtractionResult:
    pages: list[Page]
    used_ocr: bool


# --------------------------------------------------------------------------- #
# Extraction
# --------------------------------------------------------------------------- #


def extract(path: Path, file_type: str) -> ExtractionResult:
    """Dispatch to the correct extractor based on file type."""
    file_type = file_type.lower()
    if file_type == "pdf":
        return _extract_pdf(path)
    if file_type == "docx":
        return ExtractionResult(_extract_docx(path), used_ocr=False)
    if file_type in {"txt", "md", "markdown"}:
        return ExtractionResult(_extract_text(path), used_ocr=False)
    if file_type == "csv":
        return ExtractionResult(_extract_csv(path), used_ocr=False)
    if file_type == "json":
        return ExtractionResult(_extract_json(path), used_ocr=False)
    if file_type in {"png", "jpg", "jpeg", "webp", "bmp", "tiff", "image"}:
        return _extract_image(path)
    # Fallback: try to read as UTF-8 text.
    return ExtractionResult(_extract_text(path), used_ocr=False)


def _extract_pdf(path: Path) -> ExtractionResult:
    """Extract PDF text page-by-page, OCR-ing pages with no text layer."""
    import fitz  # PyMuPDF

    pages: list[Page] = []
    used_ocr = False
    with fitz.open(path) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if len(text) < _MIN_NATIVE_TEXT and ocr_service.is_available():
                # Render the page to an image and OCR it.
                pix = page.get_pixmap(dpi=200)
                img_bytes = pix.tobytes("png")
                ocr_text = ocr_service.image_bytes_to_text(img_bytes)
                if ocr_text:
                    text = ocr_text
                    used_ocr = True
            if text:
                pages.append(Page(number=i, text=text))
    return ExtractionResult(pages, used_ocr=used_ocr)


def _extract_docx(path: Path) -> list[Page]:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    # Include table cell text too.
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return [Page(number=1, text="\n".join(parts))]


def _extract_text(path: Path) -> list[Page]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return [Page(number=1, text=text)]


def _extract_csv(path: Path) -> list[Page]:
    rows: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        header: list[str] | None = None
        for i, row in enumerate(reader):
            if i == 0:
                header = row
                rows.append(" | ".join(row))
                continue
            if header and len(header) == len(row):
                rows.append(
                    ", ".join(f"{h}: {v}" for h, v in zip(header, row) if v.strip())
                )
            else:
                rows.append(" | ".join(row))
    return [Page(number=1, text="\n".join(rows))]


def _extract_json(path: Path) -> list[Page]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        data = json.loads(raw)
        pretty = json.dumps(data, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        pretty = raw
    return [Page(number=1, text=pretty)]


def _extract_image(path: Path) -> ExtractionResult:
    if not ocr_service.is_available():
        return ExtractionResult([], used_ocr=False)
    text = ocr_service.image_bytes_to_text(path.read_bytes())
    pages = [Page(number=1, text=text)] if text else []
    return ExtractionResult(pages, used_ocr=bool(text))


# --------------------------------------------------------------------------- #
# Chunking
# --------------------------------------------------------------------------- #


def chunk_pages(
    pages: list[Page],
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[ChunkData]:
    """
    Split pages into overlapping, sentence-aware chunks.

    Each chunk stays within a single page so citations remain accurate.
    """
    chunk_size = chunk_size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap

    chunks: list[ChunkData] = []
    index = 0
    for page in pages:
        for content in _split_text(page.text, chunk_size, overlap):
            content = content.strip()
            if content:
                chunks.append(ChunkData(index=index, page=page.number, content=content))
                index += 1
    return chunks


def _split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Greedy sentence-packing with character-based overlap between chunks."""
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    # Split into sentence-ish units, keeping paragraph breaks.
    sentences = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(current) + len(sentence) + 1 <= chunk_size:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                chunks.append(current)
            # Start next chunk with a tail overlap of the previous one.
            if overlap > 0 and chunks:
                tail = chunks[-1][-overlap:]
                current = f"{tail} {sentence}".strip()
            else:
                current = sentence
            # A single sentence longer than chunk_size is hard-split.
            while len(current) > chunk_size:
                chunks.append(current[:chunk_size])
                current = current[chunk_size - overlap :]
    if current:
        chunks.append(current)
    return chunks


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

_EXT_TO_TYPE = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
    ".csv": "csv",
    ".json": "json",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".bmp": "image",
    ".tiff": "image",
}


def detect_file_type(filename: str) -> str:
    """Map a filename extension to a supported file type key."""
    return _EXT_TO_TYPE.get(Path(filename).suffix.lower(), "txt")
