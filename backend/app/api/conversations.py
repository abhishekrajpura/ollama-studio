"""Conversation CRUD + message editing endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.serializers import message_to_out
from app.database.db import get_db
from app.database.models import Conversation, Message
from app.schemas.models import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageEdit,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)) -> list[Conversation]:
    """All conversations, newest-updated first."""
    return list(
        db.scalars(select(Conversation).order_by(Conversation.updated_at.desc()))
    )


@router.post("", response_model=ConversationOut)
def create_conversation(
    body: ConversationCreate, db: Session = Depends(get_db)
) -> Conversation:
    conv = Conversation(title=body.title or "New chat", model=body.model)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str, db: Session = Depends(get_db)
) -> ConversationDetail:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail(
        id=conv.id,
        title=conv.title,
        model=conv.model,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[message_to_out(m) for m in conv.messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: str, body: ConversationUpdate, db: Session = Depends(get_db)
) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if body.title is not None:
        conv.title = body.title
    if body.model is not None:
        conv.model = body.model
    db.commit()
    db.refresh(conv)
    return conv


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)) -> dict:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"deleted": conversation_id}


@router.put("/{conversation_id}/messages/{message_id}")
def edit_message(
    conversation_id: str,
    message_id: str,
    body: MessageEdit,
    db: Session = Depends(get_db),
) -> dict:
    """
    Edit a previous user prompt.

    Editing truncates the conversation: the edited message is updated and every
    message created after it is deleted, so the user can re-send from that point.
    """
    msg = db.get(Message, message_id)
    if msg is None or msg.conversation_id != conversation_id:
        raise HTTPException(status_code=404, detail="Message not found")
    if msg.role != "user":
        raise HTTPException(status_code=400, detail="Only user messages can be edited")

    msg.content = body.content
    # Delete every message that came after the edited one.
    later = db.scalars(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.created_at > msg.created_at,
        )
    )
    for m in later:
        db.delete(m)
    db.commit()
    return {"edited": message_id}
