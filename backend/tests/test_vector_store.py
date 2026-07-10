"""Integration tests for the ChromaDB-backed vector store."""

import pytest

from app.services.vector_store import VectorStore
from tests.conftest import deterministic_embed

pytestmark = pytest.mark.integration


def _seed(store, doc_id, texts, filename="doc.txt"):
    ids = [f"{doc_id}-{i}" for i in range(len(texts))]
    store.add(
        ids=ids,
        embeddings=[deterministic_embed(t) for t in texts],
        documents=texts,
        metadatas=[
            {"document_id": doc_id, "filename": filename, "page": i + 1, "chunk_index": i}
            for i in range(len(texts))
        ],
    )
    return ids


def test_add_and_count():
    store = VectorStore()
    _seed(store, "d1", ["apple pie recipe", "banana bread guide"])
    assert store.count() == 2


def test_query_returns_closest_chunk_first():
    store = VectorStore()
    _seed(store, "d1", ["the sky is blue today", "quarterly financial report"])
    hits = store.query(deterministic_embed("the sky is blue today"), top_k=2)
    assert hits[0]["content"] == "the sky is blue today"
    assert hits[0]["metadata"]["document_id"] == "d1"


def test_query_scoped_to_document_ids():
    store = VectorStore()
    _seed(store, "d1", ["content from doc one"], filename="one.txt")
    _seed(store, "d2", ["content from doc two"], filename="two.txt")
    hits = store.query(deterministic_embed("content"), top_k=5, document_ids=["d2"])
    assert all(h["metadata"]["document_id"] == "d2" for h in hits)


def test_delete_document_removes_only_that_documents_vectors():
    store = VectorStore()
    _seed(store, "d1", ["alpha", "beta"])
    _seed(store, "d2", ["gamma"])
    store.delete_document("d1")
    assert store.count() == 1
    remaining = store.collection.get()
    assert all(m["document_id"] == "d2" for m in remaining["metadatas"])


def test_add_empty_is_noop():
    store = VectorStore()
    store.add(ids=[], embeddings=[], documents=[], metadatas=[])
    assert store.count() == 0
