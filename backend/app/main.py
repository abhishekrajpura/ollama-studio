"""
Ollama Studio — FastAPI application entry point.

Wires together configuration, database initialisation, CORS, and all API
routers. Run locally with:

    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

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

# The Host check stops a website from reaching the API by pointing its own
# domain name at 127.0.0.1.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=app_settings.trusted_hosts)


@app.middleware("http")
async def refuse_other_websites(request: Request, call_next):
    """
    Refuse changes sent by pages from other websites.

    CORS only stops them reading the reply; a plain form upload would still be
    saved. Requests without an Origin (curl, scripts) are not from a web page.
    """
    origin = request.headers.get("origin")
    if origin is not None and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if urlsplit(origin).hostname not in app_settings.trusted_hosts:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    return await call_next(request)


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
