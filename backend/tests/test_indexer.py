"""Integration tests for the background indexing pipeline."""

import pytest

from app.database.db import SessionLocal
from app.database.models import Chunk, Document
from app.api.documents import delete_document
from app.services import indexer
from app.services.ollama_client import OllamaClient, OllamaError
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


def _vector_count(doc_id):
    return len(VectorStore().collection.get(where={"document_id": doc_id})["ids"])


def _chunk_count(doc_id):
    db = SessionLocal()
    try:
        return db.query(Chunk).filter(Chunk.document_id == doc_id).count()
    finally:
        db.close()


def _run_on_embed_call(monkeypatch, call_number, action):
    """Run `action` while chunk number `call_number` is being embedded."""
    calls = {"n": 0}

    async def _embed(self, text, model=None):
        calls["n"] += 1
        if calls["n"] == call_number:
            action()
        return [float(calls["n"])] * 16

    monkeypatch.setattr(OllamaClient, "embed", _embed)


LONG_TEXT = " ".join(f"Sentence number {i} with some content." for i in range(250))


async def test_cancel_midway_leaves_nothing_searchable(tmp_path, fake_ollama, monkeypatch):
    doc_id = _make_document(tmp_path, LONG_TEXT)
    _run_on_embed_call(monkeypatch, 20, lambda: indexer.request_cancel(doc_id))

    await indexer.index_document(doc_id)

    assert _vector_count(doc_id) == 0
    assert _chunk_count(doc_id) == 0


async def test_embedding_failure_leaves_nothing_searchable(tmp_path, fake_ollama, monkeypatch):
    doc_id = _make_document(tmp_path, LONG_TEXT)

    def _fail():
        raise OllamaError("model unloaded")

    _run_on_embed_call(monkeypatch, 20, _fail)

    await indexer.index_document(doc_id)

    db = SessionLocal()
    try:
        assert db.get(Document, doc_id).status == "failed"
    finally:
        db.close()
    assert _vector_count(doc_id) == 0
    assert _chunk_count(doc_id) == 0


@pytest.mark.parametrize("call_number", [3, 20, "last"])
async def test_delete_while_indexing_leaves_nothing_behind(
    tmp_path, fake_ollama, monkeypatch, call_number
):
    from app.services import document_processor as dp

    doc_id = _make_document(tmp_path, LONG_TEXT)
    if call_number == "last":
        call_number = len(dp.chunk_pages(dp.extract(tmp_path / "notes.txt", "txt").pages))

    def _delete():
        db = SessionLocal()
        try:
            delete_document(doc_id, db)
        finally:
            db.close()

    _run_on_embed_call(monkeypatch, call_number, _delete)

    await indexer.index_document(doc_id)

    assert _vector_count(doc_id) == 0
    assert _chunk_count(doc_id) == 0
