"""
Ollama Studio — FastAPI application entry point.

Wires together configuration, database initialisation, CORS, and all API
routers. Run locally with:

    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, conversations, documents, models, search, settings
from app.config import get_settings
from app.database.db import init_db

app_settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Create tables + local directories on startup.
    init_db()
    yield


app = FastAPI(
    title="Ollama Studio API",
    version="1.0.0",
    description="Local-only chat, RAG, and OCR interface for Ollama.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers.
app.include_router(models.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(search.router)
app.include_router(settings.router)


@app.get("/api/health", tags=["health"])
async def health() -> dict:
    """Liveness probe for the frontend."""
    return {"status": "ok", "service": "ollama-studio"}
