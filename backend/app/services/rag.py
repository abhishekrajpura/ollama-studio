"""
Retrieval-Augmented Generation helpers.

Given a user question, retrieve the most relevant document chunks from the
vector store, build an augmented system/context prompt, and produce citation
objects that tell the UI exactly which document + page each fact came from.
"""

from __future__ import annotations

from app.schemas.models import Citation
from app.services.ollama_client import OllamaClient
from app.services.vector_store import VectorStore

_CONTEXT_HEADER = (
    "You are answering using the retrieved context below. Use it when relevant "
    "and cite sources inline as [n]. If the context does not contain the answer, "
    "say so and answer from your own knowledge.\n\n"
    "----- RETRIEVED CONTEXT -----\n"
)


async def retrieve(
    query: str,
    top_k: int = 4,
    document_ids: list[str] | None = None,
) -> tuple[str, list[Citation]]:
    """
    Retrieve context for a query.

    Returns `(context_block, citations)`. `context_block` is empty when nothing
    relevant is found, letting the caller skip augmentation entirely.
    """
    if not query.strip():
        return "", []

    client = OllamaClient()
    embedding = await client.embed(query)

    store = VectorStore()
    hits = store.query(embedding, top_k=top_k, document_ids=document_ids)
    if not hits:
        return "", []

    lines: list[str] = [_CONTEXT_HEADER]
    citations: list[Citation] = []
    for i, hit in enumerate(hits, start=1):
        meta = hit.get("metadata", {}) or {}
        doc_name = meta.get("filename", "document")
        page = meta.get("page")
        content = hit.get("content", "")
        page_label = f", p.{page}" if page else ""
        lines.append(f"[{i}] ({doc_name}{page_label})\n{content}\n")
        citations.append(
            Citation(
                document_id=meta.get("document_id", ""),
                document=doc_name,
                page=page,
                snippet=content[:280],
            )
        )
    lines.append("----- END CONTEXT -----")
    return "\n".join(lines), citations
