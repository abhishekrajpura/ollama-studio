"""Integration tests for the background indexing pipeline."""

import pytest

from app.database.db import SessionLocal
from app.database.models import Chunk, Document
from app.services import indexer
from app.services.vector_store import VectorStore

pytestmark = pytest.mark.integration


def _make_document(tmp_path, text, name="notes.txt", file_type="txt"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    db = SessionLocal()
    try:
        doc = Document(
            filename=name,
            stored_path=str(path),
            file_type=file_type,
            size_bytes=len(text),
            status="pending",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return doc.id
    finally:
        db.close()


async def test_index_document_success(tmp_path, fake_ollama):
    text = " ".join(f"This is fact number {i} about the project." for i in range(40))
    doc_id = _make_document(tmp_path, text)

    await indexer.index_document(doc_id)

    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "indexed"
        assert doc.progress == 100.0
        assert doc.chunk_count > 0
        assert doc.error is None
        chunk_rows = db.query(Chunk).filter(Chunk.document_id == doc_id).count()
        assert chunk_rows == doc.chunk_count
    finally:
        db.close()

    # Vectors were written to Chroma for every chunk.
    assert VectorStore().count() == chunk_rows


async def test_index_empty_document_fails_gracefully(tmp_path, fake_ollama):
    doc_id = _make_document(tmp_path, "   \n   ")
    await indexer.index_document(doc_id)

    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "failed"
        # Whitespace-only input yields a page but no usable chunks.
        assert doc.error and ("No chunks" in doc.error or "No extractable text" in doc.error)
    finally:
        db.close()


async def test_index_can_be_cancelled(tmp_path, fake_ollama):
    text = " ".join(f"Chunkable sentence {i} with content." for i in range(60))
    doc_id = _make_document(tmp_path, text)

    # Request cancellation before indexing starts; the loop should honour it.
    indexer.request_cancel(doc_id)
    await indexer.index_document(doc_id)

    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "cancelled"
    finally:
        db.close()


async def test_missing_document_id_is_noop(fake_ollama):
    # Should not raise even if the document was deleted before indexing ran.
    await indexer.index_document("does-not-exist")
