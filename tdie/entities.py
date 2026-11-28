"""Technology and version recognition on top of the spaCy pipeline.

Three signals are combined:

1. **Gazetteer** matches from the ``EntityRuler`` (label ``TECH``) with the canonical
   name as entity id.
2. **Pattern rules** for technologies missing from the knowledge base: a proper-noun
   phrase directly followed by a dotted version number (``DataFlow Server 3.2.1``) or by
   a word such as *framework*, *library*, *SDK* (``the Gin framework``).
3. **Statistical NER**: ``PRODUCT``/``ORG`` spans predicted by ``en_core_web_sm`` whose
   text looks like a software name (CamelCase or alphanumeric, e.g. ``StarCoder``).

Each technology mention is then linked to the version number that follows it, including
compatibility constraints such as *or later* (>=) and ranges (*3.8 through 3.12*).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from spacy.tokens import Doc, Span

from .nlp import TECH_LABEL, get_knowledge_base

VERSION_RE = re.compile(r"^v?\d+(?:\.\d+)*(?:[a-z]\d*|-?(?:alpha|beta|rc)\d*)?$", re.I)
DOTTED_VERSION_RE = re.compile(r"^v?\d+(?:\.\d+)+[a-z]?$", re.I)
CAMEL_RE = re.compile(r"^(?:[A-Z][a-z]+[A-Z0-9][A-Za-z0-9]*|[A-Z][A-Za-z]*\d+[A-Za-z0-9]*)$")
HYPHEN_PKG_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)+$")

# Words that may sit between a technology name and its version: "requests library 2.31".
_BRIDGE_WORDS = {"version", "v", "ver", "library", "framework", "package", "module", "sdk", "release", "server"}
_KIND_NOUNS = {"framework", "library", "sdk", "toolkit", "package", "module", "plugin", "engine"}
_LOWER_BOUND = {"later", "higher", "newer", "above", "greater", "up", "onwards", "onward", "+"}
_UPPER_BOUND = {"earlier", "lower", "older", "below", "prior"}
_RANGE_WORDS = {"through", "to", "-"}
# Capitalised words that precede numbers but are not technologies.
_NOT_TECH = {
    "version", "versions", "release", "update", "phase", "step", "section", "chapter", "table", "figure",
    "fig", "score", "bleu", "page", "port", "http", "code", "the", "a", "an", "our", "we", "at", "on",
    "in", "of", "and", "or", "with", "from", "to", "inc", "api", "gpu", "gpus", "cpu", "note", "warning",
    "error", "issue", "level", "march", "april", "may", "june", "july", "january", "february",
    "august", "september", "october", "november", "december",
}
_ERRORISH = re.compile(r"(Error|Exception|Warning|BackOff|Fault)$")


@dataclass
class TechMention:
    name: str
    category: str
    text: str
    start: int            # token offsets in the segment Doc
    end: int
    segment: int
    source: str           # gazetteer | pattern | ner
    version: str | None = None
    constraint: str | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k not in ("start", "end")}


@dataclass
class AnalyzedSegment:
    index: int
    kind: str
    section: str
    text: str
    doc: Doc
    techs: list[TechMention] = field(default_factory=list)


# --------------------------------------------------------------------------- recognition
def _inside_quotes(doc: Doc, start: int) -> bool:
    """True if token ``start`` lies inside a double-quoted stretch (error messages etc.)."""
    quotes = sum(1 for t in doc[:start] if t.text == '"' or t.text.startswith('"'))
    return quotes % 2 == 1


def _has_context(doc: Doc, span: Span, segment_kind: str) -> bool:
    if segment_kind == "code":
        return True
    nxt = doc[span.end] if span.end < len(doc) else None
    return bool(nxt is not None and (VERSION_RE.match(nxt.text) or nxt.lower_ in _KIND_NOUNS))


def _gazetteer_mentions(doc: Doc, seg_index: int, seg_kind: str) -> list[TechMention]:
    kb = get_knowledge_base()
    out = []
    for ent in doc.ents:
        if ent.label_ != TECH_LABEL:
            continue
        info = kb.techs.get(ent.ent_id_) or kb.lookup(ent.text)
        if info is None:
            continue
        if info.needs_context and not _has_context(doc, ent, seg_kind):
            continue
        if _inside_quotes(doc, ent.start):
            continue
        out.append(TechMention(info.name, info.category, ent.text, ent.start, ent.end, seg_index, "gazetteer"))
    return out


def _is_name_token(tok) -> bool:
    if tok.lower_ in _NOT_TECH or tok.is_punct or tok.like_num or tok.ent_type_ == TECH_LABEL:
        return False
    text = tok.text
    return bool(text[:1].isupper() or HYPHEN_PKG_RE.match(text) or CAMEL_RE.match(text))


def _pattern_mentions(doc: Doc, seg_index: int, taken: set[int]) -> list[TechMention]:
    out = []
    for i, tok in enumerate(doc):
        is_version = DOTTED_VERSION_RE.match(tok.text) and not tok.text.lower().startswith("v")
        is_kind = tok.lower_ in _KIND_NOUNS
        if not (is_version or is_kind) or i == 0:
            continue
        j = i
        while j > 0 and i - j < 3 and (j - 1) not in taken and _is_name_token(doc[j - 1]):
            j -= 1
        if j == i:
            continue
        span = doc[j:i]
        # Sentence-initial single generic word ("Install SDK") is too weak a signal.
        if span.start == 0 and len(span) == 1 and not (CAMEL_RE.match(span.text) or HYPHEN_PKG_RE.match(span.text)):
            continue
        if _ERRORISH.search(span.text) or _inside_quotes(doc, j):
            continue
        out.append(TechMention(span.text, "software", span.text, span.start, span.end, seg_index, "pattern"))
        taken.update(range(span.start, span.end))
    return out


def _ner_mentions(doc: Doc, seg_index: int, taken: set[int]) -> list[TechMention]:
    out = []
    for ent in doc.ents:
        if ent.label_ not in {"PRODUCT", "ORG", "PERSON", "GPE", "NORP", "WORK_OF_ART"}:
            continue
        if any(i in taken for i in range(ent.start, ent.end)):
            continue
        tokens = [t for t in ent if not t.is_punct]
        if not tokens or not all(CAMEL_RE.match(t.text) for t in tokens):
            continue
        if _ERRORISH.search(ent.text) or _inside_quotes(doc, ent.start):
            continue
        out.append(TechMention(ent.text, "software", ent.text, ent.start, ent.end, seg_index, "ner"))
        taken.update(range(ent.start, ent.end))
    return out


# --------------------------------------------------------------------------- versions
def _link_versions(doc: Doc, mentions: list[TechMention]) -> None:
    for m in mentions:
        k = m.end
        while k < len(doc) and doc[k].lower_ in _BRIDGE_WORDS and m.source == "gazetteer":
            k += 1
        if k >= len(doc) or not VERSION_RE.match(doc[k].text):
            continue
        # Bare integers after a technology are versions ("Java 17"), but not percentages/units.
        if k + 1 < len(doc) and doc[k + 1].text in {"%", "GB", "MB", "ms", "seconds", "requests"}:
            continue
        m.version = doc[k].text.lstrip("vV")
        prev = doc[m.start - 1].lower_ if m.start > 0 else ""
        prev2 = doc[m.start - 2].lower_ if m.start > 1 else ""
        nxt = [t.lower_ for t in doc[k + 1:k + 3]]
        if nxt[:1] == ["+"] or (nxt[:1] == ["or"] and nxt[1:2] and nxt[1] in _LOWER_BOUND):
            m.constraint = f">={m.version}"
        elif nxt[:1] == ["or"] and nxt[1:2] and nxt[1] in _UPPER_BOUND:
            m.constraint = f"<={m.version}"
        elif (prev2, prev) == ("at", "least"):
            m.constraint = f">={m.version}"
        else:
            m.constraint = f"=={m.version}"

    # Ranges: "Python 3.8 through Python 3.12" -> ">=3.8,<=3.12" on both mentions.
    for a, b in zip(mentions, mentions[1:]):
        if a.name != b.name or not (a.version and b.version):
            continue
        between = {t.lower_ for t in doc[a.end + 1:b.start]}
        if between & _RANGE_WORDS:
            rng = f">={a.version},<={b.version}"
            a.constraint = b.constraint = rng


def analyze_segment(doc: Doc, index: int, kind: str, section: str) -> AnalyzedSegment:
    seg = AnalyzedSegment(index, kind, section, doc.text, doc)
    mentions = _gazetteer_mentions(doc, index, kind)
    taken = {i for m in mentions for i in range(m.start, m.end)}
    if kind != "code":
        mentions += _pattern_mentions(doc, index, taken)
        mentions += _ner_mentions(doc, index, taken)
    mentions.sort(key=lambda m: m.start)
    _link_versions(doc, mentions)
    seg.techs = mentions
    return seg


# --------------------------------------------------------------------------- document level
_PIN_RE = re.compile(r"(?:pip3?|npm|yarn|conda)\s+(?:install|add)\s+(?:-\S+\s+)*([A-Za-z0-9@/_.\-]+?)(==|@|>=|~=)(\d[\w.]*)")


def command_pins(text: str) -> list[tuple[str, str, str]]:
    """Package pins inside install commands: ``pip install visionkit==1.5.0``."""
    return [
        (m.group(1), m.group(2) if m.group(2) != "@" else "==", m.group(3).rstrip("."))
        for m in _PIN_RE.finditer(text)
    ]


def canonical_names(segments: list[AnalyzedSegment]) -> dict[str, str]:
    """Map lower-cased surface names to one canonical name per technology.

    Pattern/NER names that are a word-prefix of a longer discovered name are merged
    (``DataFlow`` -> ``DataFlow Server``).
    """
    names: dict[str, str] = {}
    discovered = sorted({m.name for s in segments for m in s.techs if m.source != "gazetteer"}, key=len, reverse=True)
    for s in segments:
        for m in s.techs:
            names.setdefault(m.name.lower(), m.name)
    for short in discovered:
        for long in discovered:
            if long != short and long.lower().startswith(short.lower() + " "):
                names[short.lower()] = names.get(long.lower(), long)
                break
    return names
