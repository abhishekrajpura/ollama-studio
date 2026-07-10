"""
Global search across conversations, messages, documents, and indexed chunks.

Uses SQLite LIKE matching for a simple, dependency-free full-text-ish search.
Results are unified into a single ranked list of `SearchHit`s.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Conversation, Document, Message
from app.schemas.models import SearchHit, SearchResults


def _snippet(text: str, query: str, width: int = 160) -> str:
    """Return a snippet centered on the first match of `query`."""
    low = text.lower()
    idx = low.find(query.lower())
    if idx == -1:
        return text[:width].strip()
    start = max(0, idx - width // 2)
    end = min(len(text), start + width)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{text[start:end].strip()}{suffix}"


def search(db: Session, query: str, limit: int = 40) -> SearchResults:
    query = query.strip()
    if not query:
        return SearchResults(query=query, hits=[])

    like = f"%{query}%"
    hits: list[SearchHit] = []

    # Conversations (by title) -------------------------------------------- #
    for conv in db.scalars(
        select(Conversation).where(Conversation.title.ilike(like)).limit(limit)
    ):
        hits.append(
            SearchHit(
                kind="conversation",
                id=conv.id,
                title=conv.title,
                snippet=conv.title,
                conversation_id=conv.id,
            )
        )

    # Messages (by content) ----------------------------------------------- #
    for msg in db.scalars(
        select(Message).where(Message.content.ilike(like)).limit(limit)
    ):
        conv = db.get(Conversation, msg.conversation_id)
        hits.append(
            SearchHit(
                kind="message",
                id=msg.id,
                title=(conv.title if conv else "Conversation"),
                snippet=_snippet(msg.content, query),
                conversation_id=msg.conversation_id,
            )
        )

    # Documents (by filename) --------------------------------------------- #
    for doc in db.scalars(
        select(Document).where(Document.filename.ilike(like)).limit(limit)
    ):
        hits.append(
            SearchHit(
                kind="document",
                id=doc.id,
                title=doc.filename,
                snippet=f"{doc.file_type.upper()} · {doc.chunk_count} chunks",
                document_id=doc.id,
            )
        )

    # Chunks (indexed + OCR text) ----------------------------------------- #
    for chunk in db.scalars(
        select(Chunk).where(Chunk.content.ilike(like)).limit(limit)
    ):
        doc = db.get(Document, chunk.document_id)
        hits.append(
            SearchHit(
                kind="chunk",
                id=chunk.id,
                title=(doc.filename if doc else "Document"),
                snippet=_snippet(chunk.content, query),
                document_id=chunk.document_id,
                page=chunk.page,
            )
        )

    return SearchResults(query=query, hits=hits[:limit])
