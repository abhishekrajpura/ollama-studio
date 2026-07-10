"""Unit tests for configuration handling."""

import pytest

from app.config import Settings

pytestmark = pytest.mark.unit


def test_cors_origin_list_splits_and_strips():
    s = Settings(cors_origins="http://a.com, http://b.com ,http://c.com")
    assert s.cors_origin_list == ["http://a.com", "http://b.com", "http://c.com"]


def test_cors_origin_list_ignores_blanks():
    s = Settings(cors_origins="http://a.com,,  ,")
    assert s.cors_origin_list == ["http://a.com"]


def test_derived_paths_live_under_data_dir(tmp_path):
    s = Settings(data_dir=tmp_path)
    assert s.db_path == tmp_path / "ollama_studio.db"
    assert s.chroma_path == tmp_path / "chroma"
    assert s.uploads_dir == tmp_path / "uploads"


def test_ensure_dirs_creates_directories(tmp_path):
    target = tmp_path / "nested" / "data"
    s = Settings(data_dir=target)
    s.ensure_dirs()
    assert target.exists()
    assert s.chroma_path.exists()
    assert s.uploads_dir.exists()
