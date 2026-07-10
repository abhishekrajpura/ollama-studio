"""Integration tests for the RAG retrieval helper."""

import pytest

from app.services import rag
from app.services.vector_store import VectorStore
from tests.conftest import deterministic_embed

pytestmark = pytest.mark.integration


def _seed(store, doc_id, filename, texts):
    store.add(
        ids=[f"{doc_id}-{i}" for i in range(len(texts))],
        embeddings=[deterministic_embed(t) for t in texts],
        documents=texts,
        metadatas=[
            {"document_id": doc_id, "filename": filename, "page": i + 1, "chunk_index": i}
            for i in range(len(texts))
        ],
    )


async def test_retrieve_returns_context_and_citations(fake_ollama):
    store = VectorStore()
    _seed(store, "doc-a", "handbook.pdf", ["The onboarding process takes two weeks."])

    context, citations = await rag.retrieve("The onboarding process takes two weeks.", top_k=1)

    assert "RETRIEVED CONTEXT" in context
    assert "handbook.pdf" in context
    assert len(citations) == 1
    assert citations[0].document == "handbook.pdf"
    assert citations[0].document_id == "doc-a"
    assert citations[0].page == 1
    assert citations[0].snippet


async def test_retrieve_empty_query_returns_nothing(fake_ollama):
    context, citations = await rag.retrieve("   ", top_k=3)
    assert context == ""
    assert citations == []


async def test_retrieve_with_no_indexed_docs_returns_empty(fake_ollama):
    context, citations = await rag.retrieve("anything at all", top_k=3)
    assert context == ""
    assert citations == []


async def test_retrieve_respects_top_k(fake_ollama):
    store = VectorStore()
    _seed(store, "doc-a", "notes.txt", [f"fact number {i}" for i in range(6)])
    _, citations = await rag.retrieve("fact number 1", top_k=3)
    assert len(citations) == 3
