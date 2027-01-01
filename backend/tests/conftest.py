"""
Shared pytest fixtures.

Isolation strategy
------------------
* A unique temp `DATA_DIR` is set in the environment **before** any app module
  is imported, so the SQLite engine and Chroma store live under a throwaway
  directory that is removed at the end of the session.
* `reset_state` (autouse) recreates the SQLite schema and wipes the Chroma
  collection between every test, so tests never see each other's data.
* Ollama is never contacted: `fake_ollama` monkeypatches the network methods
  (`embed`, `chat_stream`, `list_models`) with deterministic local fakes.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

import pytest

# --- Point the app at a disposable data directory BEFORE importing it. ------ #
_TMP_DATA_DIR = Path(tempfile.mkdtemp(prefix="ollama_studio_test_"))
os.environ["DATA_DIR"] = str(_TMP_DATA_DIR)
os.environ["OLLAMA_BASE_URL"] = "http://test-ollama:11434"
os.environ["EMBEDDING_MODEL"] = "test-embed"
os.environ["CHUNK_SIZE"] = "300"
os.environ["CHUNK_OVERLAP"] = "40"

# These imports now bind to the temp DATA_DIR.
from app.database.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.services.ollama_client import OllamaClient  # noqa: E402
from app.services.vector_store import VectorStore  # noqa: E402

_EMBED_DIM = 16


def deterministic_embed(text: str) -> list[float]:
    """
    A stable, dependency-free embedding: hash the text into a fixed-length
    float vector. Identical text → identical vector, and similar-prefix text
    lands near itself, which is enough for retrieval-ordering assertions.
    """
    digest = hashlib.sha256(text.strip().lower().encode()).digest()
    # Repeat the digest to fill the requested dimensionality.
    raw = (digest * ((_EMBED_DIM // len(digest)) + 1))[:_EMBED_DIM]
    return [b / 255.0 for b in raw]


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    """Create tables once for the session (also creates data dirs)."""
    init_db()
    yield
    shutil.rmtree(_TMP_DATA_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def reset_state():
    """Wipe SQLite rows and Chroma vectors before each test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    store = VectorStore()
    existing = store.collection.get()
    ids = existing.get("ids") or []
    if ids:
        store.collection.delete(ids=ids)
    yield


@pytest.fixture
def db():
    """A SQLAlchemy session for direct DB assertions in tests."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def fake_ollama(monkeypatch):
    """
    Replace all Ollama network calls with deterministic local fakes.

    Returns a small config object so individual tests can customise the
    streamed reply or the advertised model list.
    """

    class _Config:
        reply_tokens = ["Hello", ", ", "world", "!"]
        raise_on_chat = False
        models = [
            {
                "name": "llama3.2:latest",
                "size": 2_000_000_000,
                "context_length": 8192,
                "supports_vision": False,
                "parameter_size": "3B",
                "quantization": "Q4_0",
                "family": "llama",
                "modified_at": None,
            },
            {
                "name": "llava:latest",
                "size": 4_500_000_000,
                "context_length": 4096,
                "supports_vision": True,
                "parameter_size": "7B",
                "quantization": "Q4_0",
                "family": "llava",
                "modified_at": None,
            },
        ]

    cfg = _Config()

    async def _embed(self, text, model=None):
        return deterministic_embed(text)

    async def _chat_stream(self, model, messages, options=None):
        if cfg.raise_on_chat:
            from app.services.ollama_client import OllamaError

            raise OllamaError("simulated failure")
        for token in cfg.reply_tokens:
            yield token

    async def _list_models(self):
        return cfg.models

    async def _health(self):
        return True

    monkeypatch.setattr(OllamaClient, "embed", _embed)
    monkeypatch.setattr(OllamaClient, "chat_stream", _chat_stream)
    monkeypatch.setattr(OllamaClient, "list_models", _list_models)
    monkeypatch.setattr(OllamaClient, "health", _health)
    return cfg


@pytest.fixture
def client(fake_ollama):
    """A FastAPI TestClient with Ollama fully mocked."""
    from fastapi.testclient import TestClient

    from app.main import app

    # The app only answers to loopback host names, as in real use.
    with TestClient(app, base_url="http://localhost:8000") as c:
        yield c
