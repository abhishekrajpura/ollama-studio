"""Unit/integration tests for settings persistence and global search."""

import pytest

from app.database.models import Chunk, Conversation, Document, Message
from app.schemas.models import AppSettings
from app.services import search_service, settings_service

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------- #
# Settings service
# --------------------------------------------------------------------------- #


def test_settings_defaults_when_empty(db):
    settings = settings_service.get_settings_row(db)
    assert isinstance(settings, AppSettings)
    assert settings.temperature == 0.7
    assert settings.use_rag is True


def test_settings_save_and_reload(db):
    settings_service.save_settings(
        db, AppSettings(temperature=0.15, system_prompt="Be terse.", rag_top_k=8)
    )
    reloaded = settings_service.get_settings_row(db)
    assert reloaded.temperature == 0.15
    assert reloaded.system_prompt == "Be terse."
    assert reloaded.rag_top_k == 8


def test_settings_corrupt_row_falls_back_to_defaults(db):
    from app.database.models import Setting

    db.add(Setting(id="global", data="{not-json"))
    db.commit()
    assert settings_service.get_settings_row(db).temperature == 0.7


# --------------------------------------------------------------------------- #
# Search service
# --------------------------------------------------------------------------- #


def _seed_search_data(db):
    conv = Conversation(title="Vacation planning")
    db.add(conv)
    db.flush()
    db.add(Message(conversation_id=conv.id, role="user", content="How do I budget for Japan?"))
    db.add(Message(conversation_id=conv.id, role="assistant", content="Start with flights and lodging."))

    doc = Document(
        filename="japan-guide.pdf",
        stored_path="/tmp/japan-guide.pdf",
        file_type="pdf",
        size_bytes=10,
        status="indexed",
        chunk_count=1,
    )
    db.add(doc)
    db.flush()
    db.add(Chunk(document_id=doc.id, chunk_index=0, page=3, content="Trains in Japan are punctual."))
    db.commit()
    return conv, doc


def test_search_matches_conversation_title(db):
    _seed_search_data(db)
    results = search_service.search(db, "Vacation")
    kinds = {h.kind for h in results.hits}
    assert "conversation" in kinds


def test_search_matches_message_content(db):
    conv, _ = _seed_search_data(db)
    results = search_service.search(db, "budget")
    msg_hits = [h for h in results.hits if h.kind == "message"]
    assert msg_hits
    assert msg_hits[0].conversation_id == conv.id


def test_search_matches_document_and_chunk(db):
    _seed_search_data(db)
    results = search_service.search(db, "japan")
    kinds = {h.kind for h in results.hits}
    assert "document" in kinds
    # Chunk hit carries its page for citation.
    chunk_hits = [h for h in results.hits if h.kind == "chunk"]
    assert chunk_hits and chunk_hits[0].page == 3


def test_search_empty_query_returns_no_hits(db):
    _seed_search_data(db)
    assert search_service.search(db, "   ").hits == []


def test_search_no_match(db):
    _seed_search_data(db)
    assert search_service.search(db, "zzz-nonexistent-term").hits == []
