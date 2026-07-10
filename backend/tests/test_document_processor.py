"""Unit tests for text extraction and chunking."""

import json

import pytest

from app.services import document_processor as dp

pytestmark = pytest.mark.unit


# --------------------------------------------------------------------------- #
# File-type detection
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "name,expected",
    [
        ("report.pdf", "pdf"),
        ("notes.DOCX", "docx"),
        ("a.txt", "txt"),
        ("readme.md", "md"),
        ("data.csv", "csv"),
        ("payload.json", "json"),
        ("scan.PNG", "image"),
        ("photo.jpeg", "image"),
        ("weird.xyz", "txt"),  # unknown falls back to txt
    ],
)
def test_detect_file_type(name, expected):
    assert dp.detect_file_type(name) == expected


# --------------------------------------------------------------------------- #
# Chunking
# --------------------------------------------------------------------------- #


def test_split_short_text_is_single_chunk():
    chunks = dp._split_text("A short sentence.", chunk_size=300, overlap=40)
    assert chunks == ["A short sentence."]


def test_split_empty_text_returns_nothing():
    assert dp._split_text("   \n\n  ", chunk_size=300, overlap=40) == []


def test_split_long_text_produces_multiple_chunks_within_size():
    text = " ".join(f"Sentence number {i} has some words." for i in range(60))
    chunks = dp._split_text(text, chunk_size=200, overlap=30)
    assert len(chunks) > 1
    # Chunks should respect the size budget (allow small overrun for overlap tails).
    assert all(len(c) <= 260 for c in chunks)


def test_split_hard_splits_a_single_oversized_sentence():
    giant = "x" * 1000  # no sentence breaks
    chunks = dp._split_text(giant, chunk_size=200, overlap=20)
    assert len(chunks) >= 5
    assert all(len(c) <= 200 for c in chunks)


def test_chunk_pages_preserves_page_numbers():
    pages = [
        dp.Page(number=1, text="Alpha content. " * 40),
        dp.Page(number=7, text="Beta content. " * 40),
    ]
    chunks = dp.chunk_pages(pages, chunk_size=200, overlap=20)
    pages_seen = {c.page for c in chunks}
    assert pages_seen == {1, 7}
    # chunk_index is globally increasing and unique.
    indices = [c.index for c in chunks]
    assert indices == list(range(len(chunks)))


# --------------------------------------------------------------------------- #
# Extraction for text-based formats
# --------------------------------------------------------------------------- #


def test_extract_txt(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("line one\nline two", encoding="utf-8")
    result = dp.extract(p, "txt")
    assert result.used_ocr is False
    assert len(result.pages) == 1
    assert "line one" in result.pages[0].text


def test_extract_csv_pairs_headers_with_values(tmp_path):
    p = tmp_path / "data.csv"
    p.write_text("name,role\nAda,Engineer\nGrace,Admiral\n", encoding="utf-8")
    result = dp.extract(p, "csv")
    text = result.pages[0].text
    assert "name: Ada" in text
    assert "role: Admiral" in text


def test_extract_json_is_pretty_printed(tmp_path):
    p = tmp_path / "payload.json"
    p.write_text(json.dumps({"b": 2, "a": 1}), encoding="utf-8")
    result = dp.extract(p, "json")
    text = result.pages[0].text
    assert '"a": 1' in text and '"b": 2' in text


def test_extract_markdown(tmp_path):
    p = tmp_path / "doc.md"
    p.write_text("# Title\n\nSome **bold** text.", encoding="utf-8")
    result = dp.extract(p, "md")
    assert "Title" in result.pages[0].text


def test_extract_docx_reads_paragraphs(tmp_path):
    docx = pytest.importorskip("docx")
    path = tmp_path / "sample.docx"
    document = docx.Document()
    document.add_paragraph("First paragraph.")
    document.add_paragraph("Second paragraph.")
    document.save(str(path))

    result = dp.extract(path, "docx")
    assert "First paragraph." in result.pages[0].text
    assert "Second paragraph." in result.pages[0].text


def test_extract_pdf_native_text(tmp_path):
    fitz = pytest.importorskip("fitz")
    path = tmp_path / "sample.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello from a real PDF page.")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Second page content here.")
    doc.save(str(path))
    doc.close()

    result = dp.extract(path, "pdf")
    assert result.used_ocr is False
    assert len(result.pages) == 2
    assert "Hello from a real PDF" in result.pages[0].text
    assert result.pages[1].number == 2
