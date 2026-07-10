"""
ChromaDB vector store wrapper.

Stores document-chunk embeddings locally and provides similarity search for
RAG. Metadata on each vector links it back to the SQLite `Document`/`Chunk`
records so we can build source citations.
"""

from __future__ import annotations

from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings

settings = get_settings()

_COLLECTION = "documents"


class VectorStore:
    """Singleton-style wrapper around a persistent Chroma collection."""

    _client: chromadb.ClientAPI | None = None

    def __init__(self) -> None:
        if VectorStore._client is None:
            VectorStore._client = chromadb.PersistentClient(
                path=str(settings.chroma_path),
                settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
            )
        self.client = VectorStore._client
        # We supply our own embeddings, so no embedding function is configured.
        self.collection = self.client.get_or_create_collection(
            name=_COLLECTION, metadata={"hnsw:space": "cosine"}
        )

    def add(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        """Upsert a batch of chunk vectors."""
        if not ids:
            return
        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def query(
        self,
        embedding: list[float],
        top_k: int = 4,
        document_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Return the top_k most similar chunks, optionally scoped to documents."""
        where = {"document_id": {"$in": document_ids}} if document_ids else None
        result = self.collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            where=where,
        )
        hits: list[dict[str, Any]] = []
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]
        for doc, meta, dist in zip(docs, metas, dists):
            hits.append({"content": doc, "metadata": meta, "distance": dist})
        return hits

    def delete_document(self, document_id: str) -> None:
        """Remove all vectors belonging to a document."""
        self.collection.delete(where={"document_id": document_id})

    def count(self) -> int:
        return self.collection.count()
