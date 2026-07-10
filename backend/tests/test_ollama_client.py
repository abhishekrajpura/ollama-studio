"""
Tests for the Ollama client.

Network calls are intercepted with an httpx MockTransport so no real Ollama
server is required. The transport is injected by monkeypatching the module's
`httpx.AsyncClient` to always attach our handler.
"""

import json

import httpx
import pytest

from app.services import ollama_client as oc
from app.services.ollama_client import OllamaClient, OllamaError

pytestmark = pytest.mark.unit


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "name,expected",
    [
        ("llava:latest", True),
        ("llama3.2-vision:11b", True),
        ("moondream", True),
        ("qwen2.5vl:7b", True),
        ("llama3.2:latest", False),
        ("mistral", False),
        ("", False),
    ],
)
def test_name_is_vision(name, expected):
    assert OllamaClient._name_is_vision(name) is expected


def test_parse_show_extracts_context_length_and_vision():
    client = OllamaClient()
    data = {
        "model_info": {"llama.context_length": 8192, "llama.embedding_length": 4096},
        "capabilities": ["completion"],
        "details": {"families": ["llama"]},
    }
    parsed = client._parse_show("llama3.2", data)
    assert parsed["context_length"] == 8192
    assert parsed["supports_vision"] is False


def test_parse_show_detects_vision_capability():
    client = OllamaClient()
    data = {
        "model_info": {"clip.context_length": 4096},
        "capabilities": ["completion", "vision"],
        "details": {"families": ["llava"]},
    }
    parsed = client._parse_show("some-model", data)
    assert parsed["supports_vision"] is True


@pytest.mark.parametrize(
    "name,expected",
    [
        ("nomic-embed-text:latest", True),
        ("mxbai-embed-large", True),
        ("bge-m3", True),
        ("llama3.2:latest", False),
        ("qwen2.5vl:7b", False),
    ],
)
def test_name_is_embedding(name, expected):
    assert OllamaClient._name_is_embedding(name) is expected


def test_parse_show_flags_embedding_only_model():
    """A model reporting 'embedding' but not 'completion' is embedding-only."""
    client = OllamaClient()
    data = {
        "model_info": {"nomic-bert.context_length": 2048},
        "capabilities": ["embedding"],
        "details": {"families": ["nomic-bert"]},
    }
    parsed = client._parse_show("nomic-embed-text", data)
    assert parsed["is_embedding"] is True
    assert parsed["supports_vision"] is False


def test_parse_show_chat_model_is_not_embedding():
    client = OllamaClient()
    data = {
        "model_info": {"llama.context_length": 8192},
        "capabilities": ["completion"],
        "details": {"families": ["llama"]},
    }
    parsed = client._parse_show("llama3.2", data)
    assert parsed["is_embedding"] is False


def test_base_url_is_normalised():
    assert OllamaClient("http://x:11434/").base_url == "http://x:11434"


# --------------------------------------------------------------------------- #
# Transport-mocked network methods
# --------------------------------------------------------------------------- #


@pytest.fixture
def mock_transport(monkeypatch):
    """Route all httpx traffic in the ollama_client module to a handler."""

    def _install(handler):
        transport = httpx.MockTransport(handler)
        real_async_client = httpx.AsyncClient

        def factory(*args, **kwargs):
            kwargs["transport"] = transport
            return real_async_client(*args, **kwargs)

        monkeypatch.setattr(oc.httpx, "AsyncClient", factory)

    return _install


async def test_embed_returns_vector(mock_transport):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embeddings"
        body = json.loads(request.content)
        assert body["model"] == "test-embed"
        return httpx.Response(200, json={"embedding": [0.1, 0.2, 0.3]})

    mock_transport(handler)
    vector = await OllamaClient().embed("hello")
    assert vector == [0.1, 0.2, 0.3]


async def test_embed_raises_on_empty(mock_transport):
    def handler(request):
        return httpx.Response(200, json={"embedding": []})

    mock_transport(handler)
    with pytest.raises(OllamaError):
        await OllamaClient().embed("hello")


async def test_chat_stream_yields_tokens(mock_transport):
    lines = [
        json.dumps({"message": {"content": "Hel"}, "done": False}),
        json.dumps({"message": {"content": "lo"}, "done": False}),
        json.dumps({"message": {"content": "!"}, "done": True}),
    ]

    def handler(request):
        assert request.url.path == "/api/chat"
        return httpx.Response(200, content="\n".join(lines).encode())

    mock_transport(handler)
    tokens = [t async for t in OllamaClient().chat_stream("m", [{"role": "user", "content": "hi"}])]
    assert "".join(tokens) == "Hello!"


async def test_chat_stream_raises_on_error_frame(mock_transport):
    def handler(request):
        return httpx.Response(200, content=json.dumps({"error": "boom"}).encode())

    mock_transport(handler)
    with pytest.raises(OllamaError):
        async for _ in OllamaClient().chat_stream("m", []):
            pass


async def test_list_models_enriches_with_show(mock_transport):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "llava:latest",
                            "size": 123,
                            "details": {"family": "llava", "parameter_size": "7B"},
                        }
                    ]
                },
            )
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "model_info": {"llava.context_length": 4096},
                    "capabilities": ["vision"],
                    "details": {"families": ["llava"]},
                },
            )
        return httpx.Response(404)

    mock_transport(handler)
    models = await OllamaClient().list_models()
    assert len(models) == 1
    m = models[0]
    assert m["name"] == "llava:latest"
    assert m["context_length"] == 4096
    assert m["supports_vision"] is True


async def test_list_models_raises_when_unreachable(mock_transport):
    def handler(request):
        raise httpx.ConnectError("refused")

    mock_transport(handler)
    with pytest.raises(OllamaError):
        await OllamaClient().list_models()
