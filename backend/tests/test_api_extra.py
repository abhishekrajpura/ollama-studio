"""
Additional API tests covering error paths, document lifecycle endpoints,
model metadata, and message serialization (images + citations).
"""

import io
import json

import pytest

from app.services.ollama_client import OllamaClient

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------- #
# Not-found / validation error paths
# --------------------------------------------------------------------------- #


def test_get_missing_conversation_404(client):
    assert client.get("/api/conversations/nope").status_code == 404


def test_patch_missing_conversation_404(client):
    assert client.patch("/api/conversations/nope", json={"title": "x"}).status_code == 404


def test_delete_missing_conversation_404(client):
    assert client.delete("/api/conversations/nope").status_code == 404


def test_edit_missing_message_404(client):
    conv = client.post("/api/conversations", json={"title": "c"}).json()
    r = client.put(f"/api/conversations/{conv['id']}/messages/ghost", json={"content": "x"})
    assert r.status_code == 404


def test_delete_missing_document_404(client):
    assert client.delete("/api/documents/nope").status_code == 404


def test_cancel_missing_document_404(client):
    assert client.post("/api/documents/nope/cancel").status_code == 404


def test_reindex_missing_document_404(client):
    assert client.post("/api/documents/nope/reindex").status_code == 404


# --------------------------------------------------------------------------- #
# Document lifecycle: cancel + reindex on a real document
# --------------------------------------------------------------------------- #


def _upload_text_doc(client, name="doc.txt"):
    content = (" ".join(f"Fact {i} about things." for i in range(30))).encode()
    files = {"files": (name, io.BytesIO(content), "text/plain")}
    return client.post("/api/documents/upload", files=files).json()[0]


def test_cancel_existing_document_returns_ok(client):
    doc = _upload_text_doc(client)
    r = client.post(f"/api/documents/{doc['id']}/cancel")
    assert r.status_code == 200
    assert r.json()["cancelling"] == doc["id"]


def test_reindex_existing_document(client):
    doc = _upload_text_doc(client)
    # After the initial synchronous index it is 'indexed'; reindex runs again.
    r = client.post(f"/api/documents/{doc['id']}/reindex")
    assert r.status_code == 200
    listed = client.get("/api/documents").json()
    stored = next(d for d in listed if d["id"] == doc["id"])
    assert stored["status"] == "indexed"
    assert stored["chunk_count"] > 0


def test_upload_multiple_files_at_once(client):
    files = [
        ("files", ("a.txt", io.BytesIO(b"alpha content here"), "text/plain")),
        ("files", ("b.md", io.BytesIO(b"# beta\n\nbeta content"), "text/markdown")),
    ]
    r = client.post("/api/documents/upload", files=files)
    assert r.status_code == 200
    assert len(r.json()) == 2


# --------------------------------------------------------------------------- #
# Model metadata
# --------------------------------------------------------------------------- #


def test_model_metadata_endpoint(client, monkeypatch):
    async def _show(self, name):
        return {"model_info": {"llama.context_length": 8192}, "capabilities": ["completion"]}

    monkeypatch.setattr(OllamaClient, "show", _show)
    r = client.get("/api/models/llama3.2:latest/metadata")
    assert r.status_code == 200
    assert r.json()["model_info"]["llama.context_length"] == 8192


def test_models_endpoint_reports_503_when_ollama_down(client, monkeypatch):
    from app.services.ollama_client import OllamaError

    async def _boom(self):
        raise OllamaError("offline")

    monkeypatch.setattr(OllamaClient, "list_models", _boom)
    assert client.get("/api/models").status_code == 503


# --------------------------------------------------------------------------- #
# Serialization: images + citations survive a round-trip through the DB
# --------------------------------------------------------------------------- #


def test_message_with_image_is_serialized_as_data_uri(client):
    tiny_png_b64 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M9QDwADhgGAWjR9"
        "awAAAABJRU5ErkJggg=="
    )
    resp = client.post(
        "/api/chat",
        json={
            "model": "llava:latest",
            "content": "What is in this image?",
            "images": [{"data_base64": tiny_png_b64, "mime_type": "image/png"}],
            "use_rag": False,
        },
    )
    assert resp.status_code == 200
    events = [
        __import__("json").loads(line[5:].strip())
        for frame in resp.text.split("\n\n")
        for line in frame.splitlines()
        if line.startswith("data:")
    ]
    cid = events[0]["conversation_id"]
    conv = client.get(f"/api/conversations/{cid}").json()
    user_msg = conv["messages"][0]
    assert user_msg["images"]
    assert user_msg["images"][0].startswith("data:image/png;base64,")


def test_citations_persist_and_deserialize(client, db):
    from app.database.models import Chunk, Document
    from app.services.vector_store import VectorStore
    from tests.conftest import deterministic_embed

    doc = Document(
        filename="terms.pdf", stored_path="/tmp/terms.pdf", file_type="pdf",
        size_bytes=1, status="indexed", chunk_count=1,
    )
    db.add(doc)
    db.flush()
    text = "The warranty period is twelve months."
    db.add(Chunk(document_id=doc.id, chunk_index=0, page=5, content=text))
    db.commit()
    VectorStore().add(
        ids=[f"{doc.id}-0"], embeddings=[deterministic_embed(text)], documents=[text],
        metadatas=[{"document_id": doc.id, "filename": "terms.pdf", "page": 5, "chunk_index": 0}],
    )

    resp = client.post(
        "/api/chat",
        json={"model": "llama3.2:latest", "content": text, "use_rag": True, "rag_top_k": 1},
    )
    events = [
        __import__("json").loads(line[5:].strip())
        for frame in resp.text.split("\n\n")
        for line in frame.splitlines()
        if line.startswith("data:")
    ]
    cid = events[0]["conversation_id"]
    conv = client.get(f"/api/conversations/{cid}").json()
    assistant = conv["messages"][1]
    assert assistant["citations"]
    assert assistant["citations"][0]["document"] == "terms.pdf"
    assert assistant["citations"][0]["page"] == 5


def test_oversize_file_rejects_the_batch_before_saving_any(client, monkeypatch):
    from app.api import documents

    monkeypatch.setattr(documents, "_MAX_BYTES", 10)
    r = client.post(
        "/api/documents/upload",
        files=[
            ("files", ("ok.txt", b"small", "text/plain")),
            ("files", ("big.txt", b"x" * 11, "text/plain")),
        ],
    )
    assert r.status_code == 413
    assert "big.txt" in r.json()["detail"]
    assert client.get("/api/documents").json() == []


def _chat(client, **body):
    r = client.post("/api/chat", json={"model": "llama3.2:latest", "use_rag": False, **body})
    return [json.loads(l[5:]) for l in r.text.splitlines() if l.startswith("data:")][0]


def test_meta_event_carries_the_user_message_id(client):
    meta = _chat(client, content="hello")
    conv = client.get(f"/api/conversations/{meta['conversation_id']}").json()
    assert meta["user_message_id"] == conv["messages"][0]["id"]


def test_answering_an_edited_prompt_keeps_one_copy_and_its_image(client):
    image = {"data_base64": "aGk=", "mime_type": "image/png"}
    meta = _chat(client, content="original", images=[image])
    cid, user_id = meta["conversation_id"], meta["user_message_id"]
    client.put(f"/api/conversations/{cid}/messages/{user_id}", json={"content": "edited"})

    _chat(client, conversation_id=cid, regenerate_message_id=user_id)

    messages = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "edited"),
        ("assistant", "Hello, world!"),
    ]
    assert len(messages[0]["images"]) == 1


def test_replying_in_an_old_chat_moves_it_to_the_top(client):
    old = _chat(client, content="old chat")["conversation_id"]
    _chat(client, content="newer chat")
    _chat(client, conversation_id=old, content="back again", model="llama3.2:latest")
    assert client.get("/api/conversations").json()[0]["id"] == old
