"""
Background document indexing pipeline.

Steps (run off the request thread via FastAPI BackgroundTasks):
  1. extract text (with OCR fallback for scans/images)
  2. chunk intelligently
  3. embed each chunk via Ollama
  4. store vectors in ChromaDB + chunk rows in SQLite
  5. update Document.status / progress throughout

Indexing for a document can be cancelled cooperatively via `request_cancel`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.db import SessionLocal
from app.database.models import Chunk, Document
from app.services import document_processor as dp
from app.services.ollama_client import OllamaClient, OllamaError
from app.services.vector_store import VectorStore

# Document ids whose indexing has been requested to cancel.
_cancelled: set[str] = set()


def request_cancel(document_id: str) -> None:
    _cancelled.add(document_id)


def _is_cancelled(document_id: str) -> bool:
    return document_id in _cancelled


def _set_status(
    db: Session,
    doc: Document,
    *,
    status: str | None = None,
    progress: float | None = None,
    error: str | None = None,
    used_ocr: bool | None = None,
    chunk_count: int | None = None,
) -> None:
    """Persist incremental status updates so the UI progress bar can poll."""
    if status is not None:
        doc.status = status
    if progress is not None:
        doc.progress = round(progress, 1)
    if error is not None:
        doc.error = error
    if used_ocr is not None:
        doc.used_ocr = used_ocr
    if chunk_count is not None:
        doc.chunk_count = chunk_count
    db.add(doc)
    db.commit()


async def index_document(document_id: str) -> None:
    """Full async indexing routine for a single document."""
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        _set_status(db, doc, status="processing", progress=1.0, error=None)

        # 1. Extract -------------------------------------------------------- #
        try:
            result = dp.extract(Path(doc.stored_path), doc.file_type)
        except Exception as exc:  # noqa: BLE001
            _set_status(db, doc, status="failed", error=f"Extraction failed: {exc}")
            return

        _set_status(db, doc, progress=15.0, used_ocr=result.used_ocr)

        if not result.pages:
            _set_status(
                db,
                doc,
                status="failed",
                error="No extractable text found (empty document or OCR unavailable).",
            )
            return

        # 2. Chunk ---------------------------------------------------------- #
        chunks = dp.chunk_pages(result.pages)
        if not chunks:
            _set_status(db, doc, status="failed", error="No chunks produced.")
            return
        _set_status(db, doc, progress=25.0)

        # 3 + 4. Embed & store --------------------------------------------- #
        client = OllamaClient()
        store = VectorStore()
        total = len(chunks)
        batch_ids: list[str] = []
        batch_vecs: list[list[float]] = []
        batch_docs: list[str] = []
        batch_meta: list[dict] = []

        for i, chunk in enumerate(chunks):
            if _is_cancelled(document_id):
                _set_status(db, doc, status="cancelled", error="Indexing cancelled.")
                return
            try:
                vector = await client.embed(chunk.content)
            except OllamaError as exc:
                _set_status(db, doc, status="failed", error=str(exc))
                return

            chunk_row = Chunk(
                document_id=document_id,
                chunk_index=chunk.index,
                page=chunk.page,
                content=chunk.content,
            )
            db.add(chunk_row)
            db.flush()  # assign chunk_row.id

            batch_ids.append(chunk_row.id)
            batch_vecs.append(vector)
            batch_docs.append(chunk.content)
            batch_meta.append(
                {
                    "document_id": document_id,
                    "filename": doc.filename,
                    "page": chunk.page,
                    "chunk_index": chunk.index,
                }
            )

            # Flush to Chroma + DB every 16 chunks to bound memory.
            if len(batch_ids) >= 16:
                store.add(batch_ids, batch_vecs, batch_docs, batch_meta)
                db.commit()
                batch_ids, batch_vecs, batch_docs, batch_meta = [], [], [], []

            progress = 25.0 + (i + 1) / total * 70.0
            if i % 5 == 0:
                _set_status(db, doc, progress=progress)
            # Yield control so the event loop stays responsive.
            await asyncio.sleep(0)

        if batch_ids:
            store.add(batch_ids, batch_vecs, batch_docs, batch_meta)
            db.commit()

        # 5. Done ----------------------------------------------------------- #
        _set_status(
            db, doc, status="indexed", progress=100.0, chunk_count=total, error=None
        )
    finally:
        _cancelled.discard(document_id)
        db.close()


def index_document_sync(document_id: str) -> None:
    """Sync entry point for FastAPI BackgroundTasks (runs its own event loop)."""
    asyncio.run(index_document(document_id))
