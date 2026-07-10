"""
End-to-end API tests via FastAPI's TestClient.

Ollama is mocked through the `client` fixture (see conftest), so these exercise
the real routers, database, background indexing, and Chroma store together.
"""

import io
import json

import pytest

pytestmark = pytest.mark.integration


def _parse_sse(text):
    """Parse an SSE response body into a list of event dicts."""
    events = []
    for frame in text.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:].strip()))
    return events


# --------------------------------------------------------------------------- #
# Health / models / settings
# --------------------------------------------------------------------------- #


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_models(client):
    r = client.get("/api/models")
    assert r.status_code == 200
    names = [m["name"] for m in r.json()["models"]]
    assert "llama3.2:latest" in names
    assert "llava:latest" in names


def test_ollama_health(client):
    r = client.get("/api/models/health")
    assert r.status_code == 200
    assert r.json()["online"] is True


def test_settings_roundtrip(client):
    assert client.get("/api/settings").json()["temperature"] == 0.7
    r = client.put("/api/settings", json={"temperature": 0.33, "use_rag": False})
    assert r.status_code == 200
    assert client.get("/api/settings").json()["temperature"] == 0.33


# --------------------------------------------------------------------------- #
# Conversations
# --------------------------------------------------------------------------- #


def test_conversation_crud(client):
    created = client.post("/api/conversations", json={"title": "First"}).json()
    cid = created["id"]

    assert any(c["id"] == cid for c in client.get("/api/conversations").json())

    client.patch(f"/api/conversations/{cid}", json={"title": "Renamed"})
    assert client.get(f"/api/conversations/{cid}").json()["title"] == "Renamed"

    assert client.delete(f"/api/conversations/{cid}").status_code == 200
    assert client.get(f"/api/conversations/{cid}").status_code == 404


# --------------------------------------------------------------------------- #
# Chat streaming
# --------------------------------------------------------------------------- #


def test_chat_streams_and_persists(client):
    resp = client.post(
        "/api/chat",
        json={"model": "llama3.2:latest", "content": "Hi there", "use_rag": False},
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)

    types = [e["type"] for e in events]
    assert types[0] == "meta"
    assert "token" in types
    assert types[-1] == "done"

    meta = events[0]
    cid = meta["conversation_id"]

    # Reassemble streamed text.
    streamed = "".join(e["content"] for e in events if e["type"] == "token")
    assert streamed == "Hello, world!"

    # Persisted: one user + one assistant message with the full reply.
    conv = client.get(f"/api/conversations/{cid}").json()
    roles = [m["role"] for m in conv["messages"]]
    assert roles == ["user", "assistant"]
    assert conv["messages"][1]["content"] == "Hello, world!"
    # Auto-title derived from the first user message.
    assert conv["title"] == "Hi there"


def test_chat_auto_creates_and_reuses_conversation(client):
    first = _parse_sse(
        client.post(
            "/api/chat",
            json={"model": "llama3.2:latest", "content": "one", "use_rag": False},
        ).text
    )
    cid = first[0]["conversation_id"]

    second = _parse_sse(
        client.post(
            "/api/chat",
            json={
                "model": "llama3.2:latest",
                "content": "two",
                "conversation_id": cid,
                "use_rag": False,
            },
        ).text
    )
    assert second[0]["conversation_id"] == cid

    conv = client.get(f"/api/conversations/{cid}").json()
    assert len(conv["messages"]) == 4  # 2 user + 2 assistant


def test_chat_error_frame_on_failure(client, fake_ollama):
    fake_ollama.raise_on_chat = True
    events = _parse_sse(
        client.post(
            "/api/chat",
            json={"model": "llama3.2:latest", "content": "boom", "use_rag": False},
        ).text
    )
    assert any(e["type"] == "error" for e in events)


def test_regenerate_replaces_last_assistant(client):
    events = _parse_sse(
        client.post(
            "/api/chat",
            json={"model": "llama3.2:latest", "content": "hello", "use_rag": False},
        ).text
    )
    cid = events[0]["conversation_id"]
    assistant_id = events[0]["message_id"]

    regen = _parse_sse(
        client.post(
            "/api/chat",
            json={
                "model": "llama3.2:latest",
                "conversation_id": cid,
                "regenerate_message_id": assistant_id,
                "use_rag": False,
            },
        ).text
    )
    # A fresh assistant message id is issued.
    assert regen[0]["message_id"] != assistant_id

    conv = client.get(f"/api/conversations/{cid}").json()
    roles = [m["role"] for m in conv["messages"]]
    assert roles == ["user", "assistant"]  # still exactly one exchange


def test_edit_message_truncates_following_messages(client):
    events = _parse_sse(
        client.post(
            "/api/chat",
            json={"model": "llama3.2:latest", "content": "original", "use_rag": False},
        ).text
    )
    cid = events[0]["conversation_id"]
    conv = client.get(f"/api/conversations/{cid}").json()
    user_msg_id = conv["messages"][0]["id"]

    r = client.put(
        f"/api/conversations/{cid}/messages/{user_msg_id}",
        json={"content": "edited prompt"},
    )
    assert r.status_code == 200

    after = client.get(f"/api/conversations/{cid}").json()
    # Assistant reply after the edited user turn was removed.
    assert [m["role"] for m in after["messages"]] == ["user"]
    assert after["messages"][0]["content"] == "edited prompt"


def test_edit_rejects_assistant_message(client):
    events = _parse_sse(
        client.post(
            "/api/chat",
            json={"model": "llama3.2:latest", "content": "hi", "use_rag": False},
        ).text
    )
    cid = events[0]["conversation_id"]
    assistant_id = events[0]["message_id"]
    r = client.put(
        f"/api/conversations/{cid}/messages/{assistant_id}",
        json={"content": "nope"},
    )
    assert r.status_code == 400


def test_chat_with_rag_attaches_citations(client, db):
    # Seed an indexed chunk so retrieval has something to cite.
    from app.database.models import Chunk, Document
    from app.services.vector_store import VectorStore
    from tests.conftest import deterministic_embed

    doc = Document(
        filename="policy.pdf",
        stored_path="/tmp/policy.pdf",
        file_type="pdf",
        size_bytes=1,
        status="indexed",
        chunk_count=1,
    )
    db.add(doc)
    db.flush()
    text = "Refunds are processed within 30 days."
    db.add(Chunk(document_id=doc.id, chunk_index=0, page=2, content=text))
    db.commit()
    VectorStore().add(
        ids=[f"{doc.id}-0"],
        embeddings=[deterministic_embed(text)],
        documents=[text],
        metadatas=[{"document_id": doc.id, "filename": "policy.pdf", "page": 2, "chunk_index": 0}],
    )

    events = _parse_sse(
        client.post(
            "/api/chat",
            json={
                "model": "llama3.2:latest",
                "content": "Refunds are processed within 30 days.",
                "use_rag": True,
                "rag_top_k": 1,
            },
        ).text
    )
    citations = events[0]["citations"]
    assert citations and citations[0]["document"] == "policy.pdf"
    assert citations[0]["page"] == 2


# --------------------------------------------------------------------------- #
# Documents (upload → background index → delete)
# --------------------------------------------------------------------------- #


def test_document_upload_indexes_and_deletes(client):
    content = (" ".join(f"Sentence {i} about llamas." for i in range(40))).encode()
    files = {"files": ("llamas.txt", io.BytesIO(content), "text/plain")}
    r = client.post("/api/documents/upload", files=files)
    assert r.status_code == 200
    doc = r.json()[0]

    # Background indexing runs synchronously in the TestClient.
    listed = client.get("/api/documents").json()
    stored = next(d for d in listed if d["id"] == doc["id"])
    assert stored["status"] == "indexed"
    assert stored["chunk_count"] > 0

    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert all(d["id"] != doc["id"] for d in client.get("/api/documents").json())


def test_ocr_status_endpoint(client):
    r = client.get("/api/documents/ocr-status")
    assert r.status_code == 200
    assert "available" in r.json()


def test_search_endpoint(client):
    # Create a conversation via chat, then search for its title.
    client.post(
        "/api/chat",
        json={"model": "llama3.2:latest", "content": "searchable topic", "use_rag": False},
    )
    r = client.get("/api/search", params={"q": "searchable"})
    assert r.status_code == 200
    assert r.json()["hits"]
