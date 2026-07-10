"""
Thin async client around the local Ollama HTTP API.

Only the endpoints we need are wrapped:
  - GET  /api/tags        -> list installed models
  - POST /api/show        -> model metadata (context length, family, ...)
  - POST /api/chat        -> chat completion (streaming or not)
  - POST /api/embeddings  -> embeddings for RAG

Vision support is inferred from `/api/show` metadata (families/capabilities).
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.config import get_settings

settings = get_settings()

# Known vision-capable model families as a fallback when Ollama does not report
# an explicit "vision" capability. Matched case-insensitively against the model
# name and reported families.
_VISION_HINTS = (
    "llava",
    "bakllava",
    "llama3.2-vision",
    "llama-3.2-vision",
    "minicpm-v",
    "moondream",
    "llava-phi3",
    "llava-llama3",
    "qwen2-vl",
    "qwen2.5vl",
    "qwen2.5-vl",
    "gemma3",
    "granite3.2-vision",
)


class OllamaError(RuntimeError):
    """Raised when the Ollama server returns an error or is unreachable."""


class OllamaClient:
    """Async wrapper. Create one per request scope (cheap)."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")

    # -- basic reachability -------------------------------------------------- #

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    # -- models -------------------------------------------------------------- #

    async def list_models(self) -> list[dict[str, Any]]:
        """Return installed models enriched with metadata and vision detection."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
            except httpx.HTTPError as exc:  # pragma: no cover - network dependent
                raise OllamaError(f"Cannot reach Ollama at {self.base_url}: {exc}") from exc

            models = resp.json().get("models", [])
            enriched: list[dict[str, Any]] = []
            for m in models:
                name = m.get("name", "")
                details = m.get("details", {}) or {}
                info = await self._safe_show(client, name)
                enriched.append(
                    {
                        "name": name,
                        "size": m.get("size", 0),
                        "modified_at": m.get("modified_at"),
                        "family": details.get("family"),
                        "parameter_size": details.get("parameter_size"),
                        "quantization": details.get("quantization_level"),
                        "context_length": info.get("context_length"),
                        "supports_vision": info.get("supports_vision", False),
                        "is_embedding": info.get("is_embedding", False),
                    }
                )
            return enriched

    async def _safe_show(
        self, client: httpx.AsyncClient, name: str
    ) -> dict[str, Any]:
        """Call /api/show, tolerating failures for individual models."""
        try:
            resp = await client.post(f"{self.base_url}/api/show", json={"name": name})
            resp.raise_for_status()
            return self._parse_show(name, resp.json())
        except httpx.HTTPError:
            return {
                "context_length": None,
                "supports_vision": self._name_is_vision(name),
                "is_embedding": self._name_is_embedding(name),
            }

    def _parse_show(self, name: str, data: dict[str, Any]) -> dict[str, Any]:
        """Extract context length, vision, and embedding-only info from /api/show."""
        model_info = data.get("model_info", {}) or {}
        context_length = None
        for key, value in model_info.items():
            if key.endswith(".context_length"):
                context_length = value
                break

        capabilities = [c.lower() for c in (data.get("capabilities", []) or [])]
        details = data.get("details", {}) or {}
        families = details.get("families") or []
        supports_vision = (
            "vision" in capabilities
            or self._name_is_vision(name)
            or any(self._name_is_vision(f) for f in families)
        )
        # Embedding-only models can't do /api/chat. Ollama reports "embedding"
        # in capabilities (and never "completion"); fall back to name matching
        # for older Ollama versions that don't populate capabilities.
        if capabilities:
            is_embedding = "completion" not in capabilities and (
                "embedding" in capabilities or self._name_is_embedding(name)
            )
        else:
            is_embedding = self._name_is_embedding(name)
        return {
            "context_length": context_length,
            "supports_vision": supports_vision,
            "is_embedding": is_embedding,
        }

    @staticmethod
    def _name_is_vision(text: str) -> bool:
        low = (text or "").lower()
        return any(hint in low for hint in _VISION_HINTS)

    @staticmethod
    def _name_is_embedding(text: str) -> bool:
        low = (text or "").lower()
        return any(hint in low for hint in ("embed", "bge-", "gte-", "e5-", "minilm"))

    async def show(self, name: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{self.base_url}/api/show", json={"name": name})
            resp.raise_for_status()
            return resp.json()

    # -- chat ---------------------------------------------------------------- #

    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, Any]],
        options: dict[str, Any] | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream assistant tokens for a chat request.

        `messages` follows the Ollama format; user turns may include an
        `images` field (list of base64 strings) for vision models.
        Yields text deltas as they arrive.
        """
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": options or {},
        }
        async with httpx.AsyncClient(timeout=settings.ollama_timeout) as client:
            try:
                async with client.stream(
                    "POST", f"{self.base_url}/api/chat", json=payload
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            raise OllamaError(chunk["error"])
                        token = chunk.get("message", {}).get("content", "")
                        if token:
                            yield token
                        if chunk.get("done"):
                            break
            except httpx.HTTPError as exc:  # pragma: no cover - network dependent
                raise OllamaError(f"Ollama chat request failed: {exc}") from exc

    # -- embeddings ---------------------------------------------------------- #

    async def embed(self, text: str, model: str | None = None) -> list[float]:
        """Return an embedding vector for a single piece of text."""
        model = model or settings.embedding_model
        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": model, "prompt": text},
                )
                resp.raise_for_status()
            except httpx.HTTPError as exc:  # pragma: no cover - network dependent
                raise OllamaError(
                    f"Embedding failed (is '{model}' pulled?): {exc}"
                ) from exc
            data = resp.json()
            vector = data.get("embedding")
            if not vector:
                raise OllamaError(f"Empty embedding returned for model '{model}'.")
            return vector
