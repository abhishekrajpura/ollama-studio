"""Pydantic schemas for API requests and responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- #
# Generation options / settings
# --------------------------------------------------------------------------- #


class GenerationOptions(BaseModel):
    """Sampling & context options passed through to Ollama."""

    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 40
    num_predict: int = -1        # max tokens (-1 = unlimited)
    num_ctx: int = 4096          # context window
    system_prompt: str = ""
    stream: bool = True


class AppSettings(GenerationOptions):
    """Persisted application settings (superset of generation options)."""

    default_model: str | None = None
    use_rag: bool = True
    rag_top_k: int = 4


# --------------------------------------------------------------------------- #
# Chat
# --------------------------------------------------------------------------- #


class ImagePayload(BaseModel):
    """An image attached to a chat message."""

    data_base64: str = Field(..., description="Base64 image data (no data-URI prefix)")
    mime_type: str = "image/png"


class ChatRequest(BaseModel):
    """Body for POST /api/chat — sends one user turn and streams the reply."""

    conversation_id: str | None = None
    model: str
    content: str = ""
    images: list[ImagePayload] = Field(default_factory=list)
    options: GenerationOptions = Field(default_factory=GenerationOptions)
    use_rag: bool = True
    rag_top_k: int = 4
    # When regenerating, the assistant message to replace, or the (edited) user
    # message to answer again.
    regenerate_message_id: str | None = None


class Citation(BaseModel):
    document_id: str
    document: str
    page: int | None = None
    snippet: str


# --------------------------------------------------------------------------- #
# Conversations
# --------------------------------------------------------------------------- #


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    model: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    images: list[str] = Field(default_factory=list)  # data-URI strings for display
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: str
    title: str
    model: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetail(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)


class ConversationCreate(BaseModel):
    title: str = "New chat"
    model: str | None = None


class ConversationUpdate(BaseModel):
    title: str | None = None
    model: str | None = None


class MessageEdit(BaseModel):
    """Edit a previous user prompt (truncates everything after it)."""

    content: str


# --------------------------------------------------------------------------- #
# Documents / RAG
# --------------------------------------------------------------------------- #


class DocumentOut(BaseModel):
    id: str
    filename: str
    file_type: str
    size_bytes: int
    status: str
    progress: float
    error: str | None = None
    used_ocr: bool
    chunk_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


# --------------------------------------------------------------------------- #
# Search
# --------------------------------------------------------------------------- #


class SearchHit(BaseModel):
    kind: str  # 'conversation' | 'message' | 'document' | 'chunk'
    id: str
    title: str
    snippet: str
    conversation_id: str | None = None
    document_id: str | None = None
    page: int | None = None


class SearchResults(BaseModel):
    query: str
    hits: list[SearchHit] = Field(default_factory=list)
