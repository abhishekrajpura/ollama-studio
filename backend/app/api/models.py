"""Model management endpoints: list/refresh installed Ollama models + metadata."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services.ollama_client import OllamaClient, OllamaError

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
async def list_models() -> dict:
    """Return all installed Ollama models with size, context length, and vision flag."""
    client = OllamaClient()
    try:
        models = await client.list_models()
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"models": models}


@router.get("/health")
async def ollama_health() -> dict:
    """Report whether the local Ollama server is reachable."""
    client = OllamaClient()
    return {"online": await client.health(), "base_url": client.base_url}


@router.get("/{name}/metadata")
async def model_metadata(name: str) -> dict:
    """Return the raw /api/show metadata for a single model."""
    client = OllamaClient()
    try:
        return await client.show(name)
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
