"""Text normalisation, section tracking and sentence segmentation.

Turns a :class:`~tdie.loader.RawDocument` into a :class:`ProcessedDocument`: a flat list
of :class:`Segment` objects (sentences, code lines, list items, table rows), each tagged
with the section heading it belongs to. Sentence splitting uses NLTK's Punkt algorithm
with an abbreviation list tuned for technical prose, so that version numbers, file names
and dotted identifiers (``spark.executor.memory``) do not trigger false sentence breaks.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from nltk.tokenize.punkt import PunktParameters, PunktSentenceTokenizer

from .loader import CODE, HEADING, LIST_ITEM, TABLE_ROW, TEXT, RawDocument

# --------------------------------------------------------------------------- normalisation
_CHAR_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"',
    "–": "-", "—": " - ", "−": "-",
    " ": " ", " ": " ", "​": "",
    "…": "...",
    "ﬁ": "fi", "ﬂ": "fl",
}
_CHAR_TABLE = str.maketrans(_CHAR_MAP)
_MULTISPACE = re.compile(r"[ \t]+")


def normalize_text(text: str) -> str:
    """Unicode-normalise, map typographic punctuation to ASCII and collapse whitespace."""
    text = unicodedata.normalize("NFKC", text).translate(_CHAR_TABLE)
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch)[0] != "C")
    return _MULTISPACE.sub(" ", text).strip()


# --------------------------------------------------------------------------- sentences
_ABBREVIATIONS = {
    "e.g", "i.e", "etc", "vs", "approx", "fig", "eq", "no", "ver", "v", "dr", "mr", "ms",
    "inc", "ltd", "co", "cf", "al", "sec", "min", "max", "resp",
}


# Protect dots inside tokens such as "3.2.1", "config.yaml", "spark.driver.memory" and URLs.
_DOTTED_TOKEN = re.compile(r"(?<=\w)\.(?=\w)")
_DOT_PLACEHOLDER = "․"  # ONE DOT LEADER, never produced by normalize_text


def _build_sentence_tokenizer() -> PunktSentenceTokenizer:
    params = PunktParameters()
    # Abbreviations are matched after dot protection, so register the protected form too.
    params.abbrev_types = _ABBREVIATIONS | {a.replace(".", _DOT_PLACEHOLDER) for a in _ABBREVIATIONS}
    return PunktSentenceTokenizer(params)


_SENT_TOKENIZER = _build_sentence_tokenizer()


def split_sentences(text: str) -> list[str]:
    protected = _DOTTED_TOKEN.sub(_DOT_PLACEHOLDER, text)
    sentences = _SENT_TOKENIZER.tokenize(protected)
    return [s.replace(_DOT_PLACEHOLDER, ".").strip() for s in sentences if s.strip()]


# --------------------------------------------------------------------------- data model
@dataclass
class Segment:
    text: str
    kind: str          # sentence | code | list_item | table_row
    section: str
    index: int


@dataclass
class ProcessedDocument:
    doc_id: str
    source: str
    fmt: str
    title: str
    segments: list[Segment] = field(default_factory=list)

    @property
    def sections(self) -> list[str]:
        seen: list[str] = []
        for seg in self.segments:
            if seg.section not in seen:
                seen.append(seg.section)
        return seen

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.segments)


_SECTION_NUMBER = re.compile(r"^\d+(\.\d+)*\.?\s+")


def preprocess(raw: RawDocument) -> ProcessedDocument:
    title = ""
    section = "Preamble"
    segments: list[Segment] = []

    def add(text: str, kind: str) -> None:
        segments.append(Segment(text=text, kind=kind, section=section, index=len(segments)))

    for block in raw.blocks:
        text = normalize_text(block.text)
        if not text:
            continue
        if block.kind == HEADING:
            heading = _SECTION_NUMBER.sub("", text)
            if not title:
                title = heading
            section = heading
            continue
        if not title:
            title = text[:80]
        if block.kind == TEXT:
            for sent in split_sentences(text):
                add(sent, "sentence")
        elif block.kind == CODE:
            add(text, "code")
        elif block.kind in (LIST_ITEM, TABLE_ROW):
            add(text, block.kind)

    return ProcessedDocument(raw.doc_id, raw.source, raw.fmt, title or raw.doc_id, segments)
