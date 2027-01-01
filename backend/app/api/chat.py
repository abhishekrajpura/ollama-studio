"""
Chat endpoint with Server-Sent-Events streaming.

Flow for POST /api/chat:
  1. Resolve or create the conversation.
  2. Either append a new user message (+images) OR set up a regeneration.
  3. If RAG is enabled, retrieve context + citations from indexed documents.
  4. Build the Ollama message list (system prompt, optional context, history).
  5. Stream assistant tokens to the client as SSE events, persisting the final
     assistant message (even if the client disconnects / hits "Stop").

SSE event shapes (each a JSON object on a `data:` line):
  {"type":"meta", "conversation_id":..., "message_id":..., "user_message_id":...,
   "citations":[...]}
  {"type":"token","content":"..."}
  {"type":"done"}
  {"type":"error","detail":"..."}
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.db import SessionLocal, get_db
from app.database.models import Conversation, Message, MessageImage
from app.schemas.models import ChatRequest, Citation
from app.services import rag
from app.services.ollama_client import OllamaClient, OllamaError

router = APIRouter(prefix="/api", tags=["chat"])


def _sse(payload: dict) -> str:
    """Format a dict as a single SSE `data:` frame."""
    return f"data: {json.dumps(payload)}\n\n"


def _history_for_ollama(
    db: Session, conversation_id: str, system_prompt: str, context_block: str
) -> list[dict]:
    """Build the message array sent to Ollama from stored conversation history."""
    messages: list[dict] = []
    if system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()})
    if context_block:
        messages.append({"role": "system", "content": context_block})

    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    for row in rows:
        if row.role not in {"user", "assistant"}:
            continue
        entry: dict = {"role": row.role, "content": row.content}
        if row.images:
            entry["images"] = [img.data_base64 for img in row.images]
        messages.append(entry)
    return messages


@router.post("/chat")
async def chat(body: ChatRequest, db: Session = Depends(get_db)) -> StreamingResponse:
    # 1. Resolve conversation ------------------------------------------------ #
    conv: Conversation | None = None
    if body.conversation_id:
        conv = db.get(Conversation, body.conversation_id)
    if conv is None:
        conv = Conversation(title="New chat", model=body.model)
        db.add(conv)
        db.commit()
        db.refresh(conv)
    conv.model = body.model

    # 2. New user turn OR regeneration -------------------------------------- #
    user_message_id: str | None = None
    if body.regenerate_message_id:
        # Target is an assistant reply: remove it and anything after it, then
        # answer the preceding user turn again. Target is a user turn (just
        # edited): keep it, with its images, and answer it.
        target = db.get(Message, body.regenerate_message_id)
        if target is not None:
            later = db.scalars(
                select(Message).where(
                    Message.conversation_id == conv.id,
                    Message.created_at >= target.created_at,
                )
            )
            for m in later:
                if m is target and target.role == "user":
                    continue
                db.delete(m)
            db.commit()
        query_text = _last_user_text(db, conv.id)
    else:
        user_msg = Message(
            conversation_id=conv.id, role="user", content=body.content, model=body.model
        )
        db.add(user_msg)
        db.flush()
        for img in body.images:
            db.add(
                MessageImage(
                    message_id=user_msg.id,
                    data_base64=img.data_base64,
                    mime_type=img.mime_type,
                )
            )
        # Auto-title from the first user message.
        if conv.title == "New chat" and body.content.strip():
            conv.title = body.content.strip()[:60]
        db.commit()
        user_message_id = user_msg.id
        query_text = body.content

    # 3. RAG retrieval ------------------------------------------------------- #
    context_block = ""
    citations: list[Citation] = []
    if body.use_rag and query_text.strip():
        try:
            context_block, citations = await rag.retrieve(query_text, body.rag_top_k)
        except OllamaError:
            # RAG is best-effort; never block the chat if embeddings fail.
            context_block, citations = "", []

    # 4. Build Ollama messages ---------------------------------------------- #
    messages = _history_for_ollama(
        db, conv.id, body.options.system_prompt, context_block
    )
    options = {
        "temperature": body.options.temperature,
        "top_p": body.options.top_p,
        "top_k": body.options.top_k,
        "num_predict": body.options.num_predict,
        "num_ctx": body.options.num_ctx,
    }

    # Pre-create the assistant message so we can persist partial output.
    assistant = Message(
        conversation_id=conv.id,
        role="assistant",
        content="",
        model=body.model,
        citations=json.dumps([c.model_dump() for c in citations]) if citations else None,
    )
    db.add(assistant)
    db.commit()
    db.refresh(assistant)

    conversation_id = conv.id
    assistant_id = assistant.id
    model = body.model

    async def event_stream() -> AsyncGenerator[str, None]:
        client = OllamaClient()
        accumulated: list[str] = []
        yield _sse(
            {
                "type": "meta",
                "conversation_id": conversation_id,
                "message_id": assistant_id,
                "user_message_id": user_message_id,
                "citations": [c.model_dump() for c in citations],
            }
        )
        try:
            async for token in client.chat_stream(model, messages, options):
                accumulated.append(token)
                yield _sse({"type": "token", "content": token})
            yield _sse({"type": "done"})
        except OllamaError as exc:
            yield _sse({"type": "error", "detail": str(exc)})
        finally:
            # Persist whatever was generated (covers Stop / disconnect too).
            _persist_assistant(assistant_id, "".join(accumulated))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _last_user_text(db: Session, conversation_id: str) -> str:
    row = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.role == "user")
        .order_by(Message.created_at.desc())
        .limit(1)
    ).first()
    return row.content if row else ""


def _persist_assistant(message_id: str, content: str) -> None:
    """Save the assistant message using a fresh session (generator is detached)."""
    db = SessionLocal()
    try:
        msg = db.get(Message, message_id)
        if msg is not None:
            msg.content = content
            conv = db.get(Conversation, msg.conversation_id)
            if conv is not None:
                # Touch updated_at so the sidebar re-sorts.
                conv.updated_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
