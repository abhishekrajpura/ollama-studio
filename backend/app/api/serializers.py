"""Helpers to convert ORM rows into API response schemas."""

from __future__ import annotations

import json

from app.database.models import Message
from app.schemas.models import Citation, MessageOut


def message_to_out(msg: Message) -> MessageOut:
    """Serialize a Message ORM row, decoding citations and image data-URIs."""
    citations: list[Citation] = []
    if msg.citations:
        try:
            citations = [Citation(**c) for c in json.loads(msg.citations)]
        except (json.JSONDecodeError, TypeError, ValueError):
            citations = []

    images = [f"data:{img.mime_type};base64,{img.data_base64}" for img in msg.images]

    return MessageOut(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        model=msg.model,
        citations=citations,
        images=images,
        created_at=msg.created_at,
    )
