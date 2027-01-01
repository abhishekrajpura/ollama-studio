"""Document upload, listing, status polling, cancellation, and deletion."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.db import get_db
from app.database.models import Document
from app.schemas.models import DocumentOut
from app.services import document_processor as dp
from app.services import indexer, ocr_service
from app.services.vector_store import VectorStore

settings = get_settings()
router = APIRouter(prefix="/api/documents", tags=["documents"])

# Max upload size (200 MB) — generous for "large file support".
_MAX_BYTES = 200 * 1024 * 1024


@router.get("", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db)) -> list[Document]:
    return list(db.scalars(select(Document).order_by(Document.created_at.desc())))


@router.get("/ocr-status")
def ocr_status() -> dict:
    """Report whether OCR is available on this host."""
    return {"available": ocr_service.is_available()}


@router.post("/upload", response_model=list[DocumentOut])
async def upload_documents(
    background: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
) -> list[Document]:
    """Upload one or more files and kick off background indexing for each."""
    # Check every size before saving anything: an error part-way through would
    # drop the background tasks and leave earlier files "pending" for good.
    for upload in files:
        if (upload.size or 0) > _MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"'{upload.filename}' exceeds the {_MAX_BYTES // (1024*1024)}MB limit.",
            )

    created: list[Document] = []
    for upload in files:
        data = await upload.read()
        file_type = dp.detect_file_type(upload.filename or "file.txt")
        stored_name = f"{uuid.uuid4()}_{Path(upload.filename or 'file').name}"
        stored_path = settings.uploads_dir / stored_name
        stored_path.write_bytes(data)

        doc = Document(
            filename=upload.filename or stored_name,
            stored_path=str(stored_path),
            file_type=file_type,
            size_bytes=len(data),
            status="pending",
            progress=0.0,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        # Index off the request thread so uploads return immediately.
        background.add_task(indexer.index_document_sync, doc.id)
        created.append(doc)

    return created


@router.post("/{document_id}/cancel")
def cancel_indexing(document_id: str, db: Session = Depends(get_db)) -> dict:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    indexer.request_cancel(document_id)
    return {"cancelling": document_id}


@router.post("/{document_id}/reindex", response_model=DocumentOut)
def reindex(
    document_id: str, background: BackgroundTasks, db: Session = Depends(get_db)
) -> Document:
    """Re-run indexing for a document (e.g. after a failure)."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    # Clear previous vectors/chunks before re-indexing.
    VectorStore().delete_document(document_id)
    for chunk in list(doc.chunks):
        db.delete(chunk)
    doc.status = "pending"
    doc.progress = 0.0
    doc.error = None
    doc.chunk_count = 0
    db.commit()
    db.refresh(doc)
    background.add_task(indexer.index_document_sync, document_id)
    return doc


@router.delete("/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)) -> dict:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.status in {"pending", "processing"}:
        indexer.request_cancel(document_id)

    # Remove the DB rows first: an indexer still running then sees the document
    # is gone and clears any vectors it adds after the delete below.
    stored_path = Path(doc.stored_path)
    db.delete(doc)
    db.commit()
    VectorStore().delete_document(document_id)
    try:
        stored_path.unlink(missing_ok=True)
    except OSError:
        pass
    return {"deleted": document_id}
