"""
SQLite database engine and session management.

SQLite stores all *metadata*: conversations, messages, files, document/chunk
records, and settings. Vector embeddings live separately in ChromaDB.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

# `check_same_thread=False` is required because FastAPI may access the session
# from different threads within the same request lifecycle.
engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False},
    echo=False,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a scoped DB session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables. Import models first so they register on `Base`."""
    from app.database import models  # noqa: F401  (import registers tables)

    Base.metadata.create_all(bind=engine)
