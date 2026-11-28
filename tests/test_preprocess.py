from pathlib import Path

import pytest

from tdie.loader import UnsupportedFormatError, iter_documents, load_document
from tdie.preprocess import normalize_text, preprocess, split_sentences

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


def test_normalize_text_maps_typography():
    assert normalize_text("“Hello” – it’s fine") == "\"Hello\" - it's fine"


def test_split_sentences_keeps_versions_and_dotted_names():
    text = "Install Django 4.2.1 first. Then set spark.driver.memory=2g, e.g. in config.yaml. Done."
    assert split_sentences(text) == [
        "Install Django 4.2.1 first.",
        "Then set spark.driver.memory=2g, e.g. in config.yaml.",
        "Done.",
    ]


def test_unsupported_format(tmp_path):
    bad = tmp_path / "file.xyz"
    bad.write_text("x")
    with pytest.raises(UnsupportedFormatError):
        load_document(bad)


@pytest.mark.parametrize("fmt", ["md", "docx", "pdf"])
def test_every_format_loads(fmt):
    docs = [d for d in iter_documents(SAMPLES) if d.fmt == fmt]
    assert docs, f"no {fmt} sample found"
    for raw in docs:
        doc = preprocess(raw)
        assert doc.title
        assert len(doc.segments) > 5


def test_docx_code_lines_and_sections():
    doc = preprocess(load_document(SAMPLES / "install_guide_dataflow.docx"))
    code = [s for s in doc.segments if s.kind == "code"]
    assert "pip install -r requirements.txt" in [s.text for s in code]
    assert "Troubleshooting" in doc.sections


def test_pdf_wrapped_lines_are_joined():
    doc = preprocess(load_document(SAMPLES / "research_paper_excerpt.pdf"))
    assert any("Hugging Face Transformers 4.35 library" in s.text for s in doc.segments)


def test_markdown_tables_and_lists():
    doc = preprocess(load_document(SAMPLES / "api_reference_payments.md"))
    assert "401 | Unauthorized: invalid API key" in [s.text for s in doc.segments if s.kind == "table_row"]
    doc = preprocess(load_document(SAMPLES / "shopfront_readme.md"))
    assert "JWT_EXPIRY=3600" in [s.text for s in doc.segments if s.kind == "list_item"]
