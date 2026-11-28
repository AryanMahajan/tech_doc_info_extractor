"""spaCy pipeline construction and the technology knowledge base.

The pipeline is ``en_core_web_sm`` with three additions:

* a tokenizer tweak so hyphenated package names (``scikit-learn``, ``psycopg2-binary``)
  and ``C++17``-style tokens stay intact or split predictably;
* an ``EntityRuler`` (placed *before* the statistical NER) loaded with patterns
  generated from ``resources/technologies.json``; every match gets the label ``TECH``
  and the canonical technology name as its entity id;
* the statistical NER itself, whose ``PRODUCT``/``ORG`` predictions are later used as
  a fallback signal for technologies missing from the knowledge base.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import spacy
from spacy.lang.char_classes import ALPHA, ALPHA_LOWER, ALPHA_UPPER, CONCAT_QUOTES, LIST_ELLIPSES, LIST_ICONS
from spacy.language import Language
from spacy.util import compile_infix_regex

RESOURCES = Path(__file__).resolve().parent / "resources"
TECH_LABEL = "TECH"
DEFAULT_MODEL = "en_core_web_sm"


@dataclass(frozen=True)
class TechInfo:
    name: str
    category: str
    needs_context: bool = False


class KnowledgeBase:
    """Canonical technology names, categories and their surface-form aliases."""

    def __init__(self, path: Path = RESOURCES / "technologies.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.techs: dict[str, TechInfo] = {}
        self.patterns: list[dict] = []
        self._by_lower: dict[str, str] = {}
        for category, entries in data.items():
            if category.startswith("_"):
                continue
            for name, meta in entries.items():
                info = TechInfo(name, category, bool(meta.get("needs_context")))
                self.techs[name] = info
                for alias in [name, *meta.get("aliases", [])]:
                    self._by_lower[alias.lower()] = name
                    self.patterns.append(self._pattern(alias, name, meta.get("case_sensitive", False)))

    @staticmethod
    def _pattern(alias: str, name: str, case_sensitive: bool) -> dict:
        tokens = _tokenizer_only().make_doc(alias)
        attr = "ORTH" if case_sensitive else "LOWER"
        token_pattern = [{attr: t.text if case_sensitive else t.text.lower()} for t in tokens]
        return {"label": TECH_LABEL, "pattern": token_pattern, "id": name}

    def lookup(self, surface: str) -> TechInfo | None:
        name = self._by_lower.get(surface.lower())
        return self.techs.get(name) if name else None

    def __contains__(self, surface: str) -> bool:
        return surface.lower() in self._by_lower

    def __len__(self) -> int:
        return len(self.techs)


# --------------------------------------------------------------------------- tokenizer
def _customise_tokenizer(nlp: Language) -> None:
    # Default infixes minus the rule that splits on hyphens between letters.
    infixes = (
        LIST_ELLIPSES
        + LIST_ICONS
        + [
            r"(?<=[0-9])[+\-\*^](?=[0-9-])",
            r"(?<=[{al}{q}])\.(?=[{au}{q}])".format(al=ALPHA_LOWER, au=ALPHA_UPPER, q=CONCAT_QUOTES),
            r"(?<=[{a}]),(?=[{a}])".format(a=ALPHA),
            r"(?<=[{a}0-9])[:<>=/](?=[{a}])".format(a=ALPHA),
        ]
    )
    nlp.tokenizer.infix_finditer = compile_infix_regex(infixes).finditer
    # "C++17" -> "C++" "17" so the language and its standard version are separate tokens.
    for std in ("98", "03", "11", "14", "17", "20", "23", "26"):
        nlp.tokenizer.add_special_case(f"C++{std}", [{"ORTH": "C++"}, {"ORTH": std}])


@lru_cache(maxsize=1)
def _tokenizer_only() -> Language:
    nlp = spacy.blank("en")
    _customise_tokenizer(nlp)
    return nlp


@lru_cache(maxsize=1)
def get_knowledge_base() -> KnowledgeBase:
    return KnowledgeBase()


@lru_cache(maxsize=2)
def build_nlp(model: str = DEFAULT_MODEL) -> Language:
    try:
        nlp = spacy.load(model)
    except OSError as exc:  # pragma: no cover - environment problem
        raise RuntimeError(
            f"spaCy model '{model}' is not installed. Run: python -m spacy download {model}"
        ) from exc
    _customise_tokenizer(nlp)
    ruler = nlp.add_pipe(
        "entity_ruler",
        name="tech_ruler",
        before="ner" if "ner" in nlp.pipe_names else None,
        config={"overwrite_ents": True},
    )
    ruler.add_patterns(get_knowledge_base().patterns)
    return nlp
