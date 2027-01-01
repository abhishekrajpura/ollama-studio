"""
Application configuration.

All settings are loaded from environment variables (optionally via a `.env`
file). Sensible defaults are provided so the app runs out of the box against a
standard local Ollama installation.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, validated application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Ollama ---
    # Use 127.0.0.1 (not "localhost"): on macOS "localhost" can resolve to the
    # IPv6 ::1 first, where Ollama isn't listening, causing connection hangs.
    ollama_base_url: str = "http://127.0.0.1:11434"
    embedding_model: str = "nomic-embed-text"

    # --- Storage ---
    data_dir: Path = Path("./data")

    # --- CORS ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- OCR ---
    ocr_languages: str = "eng"

    # --- Document chunking ---
    chunk_size: int = 1000
    chunk_overlap: int = 150

    # --- Networking timeouts (seconds) ---
    ollama_timeout: float = 300.0

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins as a clean list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_hosts(self) -> list[str]:
        """Host names the API answers to: this computer, plus any in CORS_ORIGINS."""
        configured = (urlsplit(o).hostname for o in self.cors_origin_list)
        return sorted({"localhost", "127.0.0.1", *(h for h in configured if h)})

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ollama_studio.db"

    @property
    def chroma_path(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    def ensure_dirs(self) -> None:
        """Create all required local directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_path.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (single source of truth)."""
    settings = Settings()
    settings.ensure_dirs()
    return settings
