"""Relationship extraction between technologies using spaCy dependency parses.

For every sentence the extractor finds *relation triggers*: verbs (or the adjective
``compatible``) whose lemma appears in :data:`TRIGGERS`. It then resolves

* the **subject**: the trigger's ``nsubj`` (or the noun a relative/participial clause
  modifies, or the subject inherited through ``conj``/``xcomp``/``advcl``); when the
  subject is not itself a technology (``The web dashboard``, ``It``), the document's
  primary system is used instead;
* the **objects**: technologies inside the subtrees of ``dobj``/``attr``/``agent`` and
  of selected prepositions, without descending into nested clauses (which are handled
  as triggers of their own); for passives without an agent the ``nsubjpass`` becomes
  the object (``PostgreSQL 14 is required``).

Negation (``not compatible with``) flips the relation to ``INCOMPATIBLE_WITH``. A small
noun-phrase rule also links ``X with Y`` / ``X on Y`` inside a single phrase
(``PyTorch 2.1 with CUDA 12.1``, ``Spark 3.4.1 on Hadoop 3.3.6``).
"""
from __future__ import annotations

from dataclasses import dataclass

from spacy.tokens import Token

from .entities import AnalyzedSegment, TechMention

REQUIRES, USES, WRITTEN_IN, RUNS_ON = "REQUIRES", "USES", "WRITTEN_IN", "RUNS_ON"
COMPATIBLE, INCOMPATIBLE = "COMPATIBLE_WITH", "INCOMPATIBLE_WITH"

# lemma -> (relation, allowed prepositions for objects)
TRIGGERS: dict[str, tuple[str, set[str]]] = {
    "require": (REQUIRES, set()),
    "need": (REQUIRES, set()),
    "depend": (REQUIRES, {"on", "upon"}),
    "rely": (REQUIRES, {"on", "upon"}),
    "use": (USES, set()),
    "utilize": (USES, set()),
    "leverage": (USES, set()),
    "build": (USES, {"with", "on", "using", "upon", "atop"}),
    "base": (USES, {"on", "upon"}),
    "implement": (USES, {"with", "using", "in"}),
    "power": (USES, {"by"}),
    "manage": (USES, {"by", "with"}),
    "monitor": (USES, {"with", "by", "using"}),
    "serve": (USES, {"by", "with"}),
    "handle": (USES, {"by", "with"}),
    "track": (USES, {"with", "by", "using"}),
    "test": (USES, {"with", "using"}),
    "store": (USES, {"in"}),
    "deploy": (RUNS_ON, {"to", "on", "using", "with"}),
    "run": (RUNS_ON, {"on"}),
    "host": (RUNS_ON, {"on"}),
    "write": (WRITTEN_IN, {"in"}),
    "code": (WRITTEN_IN, {"in"}),
    "develop": (WRITTEN_IN, {"in", "with"}),
    "support": (COMPATIBLE, set()),
    "compatible": (COMPATIBLE, {"with"}),
    "incompatible": (INCOMPATIBLE, {"with"}),
}
_CLAUSE_DEPS = {"relcl", "acl", "advcl", "ccomp", "xcomp", "conj", "parataxis", "csubj"}
_REL_PRONOUNS = {"which", "that", "who"}
# Heads that make a compound technology describe something else ("the Python SDK").
_OPAQUE_HEADS = {"sdk", "sdks", "client", "clients", "binding", "bindings", "api", "dependency", "dependencies", "wrapper"}
_OBJECT_DEPS = {"dobj", "attr", "oprd", "acomp"}
# Tokens after a tool name that show it is being invoked as a command ("pip install x").
_COMMAND_NEXT = {"install", "run", "add", "build", "compose", "rollout", "apply", "-m", "-r", "init", "clone"}


def _in_command(m: TechMention, doc) -> bool:
    if m.end >= len(doc):
        return False
    nxt = doc[m.end].text.lower()
    return nxt in _COMMAND_NEXT or nxt.endswith(".py")


@dataclass
class Relation:
    source: str
    relation: str
    target: str
    target_version: str | None
    target_constraint: str | None
    evidence: str
    section: str
    segment: int
    method: str = "dependency"

    def key(self) -> tuple[str, str, str]:
        return (self.source.lower(), self.relation, self.target.lower())

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "relation": self.relation,
            "target": self.target,
            "target_version": self.target_version,
            "target_constraint": self.target_constraint,
            "evidence": self.evidence,
            "section": self.section,
            "segment": self.segment,
            "method": self.method,
        }


class _SentenceIndex:
    """Maps tokens to the technology mentions covering them."""

    def __init__(self, seg: AnalyzedSegment, canon: dict[str, str]):
        self.by_token: dict[int, TechMention] = {}
        self.canon = canon
        for m in seg.techs:
            for i in range(m.start, m.end):
                self.by_token[i] = m

    def name(self, m: TechMention) -> str:
        return self.canon.get(m.name.lower(), m.name)

    def tech_of(self, tok: Token, as_subject: bool = False) -> TechMention | None:
        if tok.i in self.by_token:
            return self.by_token[tok.i]
        for child in tok.children:
            if child.dep_ == "appos" and child.i in self.by_token:
                return self.by_token[child.i]
        if as_subject and tok.lower_ in _OPAQUE_HEADS:
            return None
        for child in tok.children:
            if child.dep_ in {"compound", "nmod", "amod"} and child.i in self.by_token:
                return self.by_token[child.i]
        return None

    def techs_in(self, tok: Token) -> list[TechMention]:
        """Technology mentions in ``tok``'s subtree, not entering nested clauses
        (except coordinated noun phrases)."""
        found: list[TechMention] = []
        stack = [tok]
        while stack:
            t = stack.pop()
            m = self.by_token.get(t.i)
            if m is not None and m not in found:
                found.append(m)
            for c in t.children:
                if c.dep_ in _CLAUSE_DEPS and not (c.dep_ == "conj" and c.pos_ in {"PROPN", "NOUN", "NUM", "X"}):
                    continue
                if c.dep_ == "acl" or c.dep_ == "relcl":
                    continue
                stack.append(c)
        return sorted(found, key=lambda m: m.start)


def _is_passive(tok: Token) -> bool:
    return any(c.dep_ in {"auxpass", "nsubjpass"} for c in tok.children)


def _negated(tok: Token) -> bool:
    if any(c.dep_ == "neg" for c in tok.children):
        return True
    # "is not compatible": negation hangs off the copula.
    return tok.dep_ == "acomp" and any(c.dep_ == "neg" for c in tok.head.children)


def _subject_token(tok: Token) -> Token | None:
    for c in tok.children:
        if c.dep_ in {"nsubj", "nsubjpass", "csubj"}:
            if c.lower_ in _REL_PRONOUNS and tok.dep_ == "relcl":
                return tok.head
            return c
    if tok.dep_ in {"relcl", "acl"}:
        head = tok.head
        # "VisionKit is a toolkit written in C++": go from the attribute noun to the copula's subject.
        if head.dep_ in {"attr", "dobj"} and head.head.pos_ in {"AUX", "VERB"}:
            inner = _subject_token(head.head)
            return inner or head
        return head
    if tok.dep_ == "acomp":
        return _subject_token(tok.head)
    if tok.dep_ in {"conj", "xcomp", "advcl"} and tok.head is not tok:
        return _subject_token(tok.head)
    return None


def _object_tokens(tok: Token, preps: set[str], passive: bool) -> list[Token]:
    objs: list[Token] = []
    for c in tok.children:
        if c.dep_ in _OBJECT_DEPS:
            objs.append(c)
        elif c.dep_ == "agent":
            objs.extend(g for g in c.children if g.dep_ == "pobj")
        elif c.dep_ == "prep" and c.lower_ in preps:
            objs.extend(g for g in c.children if g.dep_ in {"pobj", "pcomp"})
        elif c.dep_ in {"xcomp", "advcl"} and c.lower_ == "using":
            objs.extend(g for g in c.children if g.dep_ == "dobj")
    if passive and not any(c.dep_ == "agent" for c in tok.children):
        if not objs or tok.lemma_ in {"require", "need", "use", "support"}:
            objs.extend(c for c in tok.children if c.dep_ == "nsubjpass")
    return objs


def _trigger(tok: Token) -> tuple[str, set[str]] | None:
    lemma = tok.lemma_.lower()
    if tok.pos_ in {"VERB", "AUX"} or (tok.pos_ == "ADJ" and lemma in {"compatible", "incompatible"}):
        return TRIGGERS.get(lemma)
    return None


def extract_relations(seg: AnalyzedSegment, canon: dict[str, str], primary: str | None) -> list[Relation]:
    if len(seg.techs) == 0 or seg.kind == "code":
        return []
    idx = _SentenceIndex(seg, canon)
    doc = seg.doc
    relations: list[Relation] = []

    def add(src: str, rel: str, tgt: TechMention, method: str = "dependency") -> None:
        tgt_name = idx.name(tgt)
        if src.lower() == tgt_name.lower() or _in_command(tgt, doc):
            return
        relations.append(
            Relation(src, rel, tgt_name, tgt.version, tgt.constraint, seg.text, seg.section, seg.index, method)
        )

    for tok in doc:
        trig = _trigger(tok)
        if trig is None:
            continue
        relation, preps = trig
        passive = _is_passive(tok)
        objects: list[TechMention] = []
        for obj in _object_tokens(tok, preps, passive):
            objects.extend(m for m in idx.techs_in(obj) if m not in objects)
        if not objects:
            continue

        subj_tok = _subject_token(tok)
        subj_is_object = passive and subj_tok is not None and any(
            m in objects for m in idx.techs_in(subj_tok)
        )
        subj = None
        if subj_tok is not None and not subj_is_object:
            subj = idx.tech_of(subj_tok, as_subject=True)
        source = idx.name(subj) if subj else primary
        if not source:
            continue

        if _negated(tok):
            relation = INCOMPATIBLE if relation in {COMPATIBLE, REQUIRES, USES} else relation
        for obj in objects:
            rel = relation
            if rel == WRITTEN_IN and obj.category != "language":
                rel = USES
            if rel == USES and tok.lemma_ in {"implement", "develop"} and obj.category == "language":
                rel = WRITTEN_IN
            if rel == RUNS_ON and obj.category != "platform":
                rel = USES
            add(source, rel, obj)

    # Noun-phrase rule: "PyTorch 2.1 with CUDA 12.1", "Spark 3.4.1 on Hadoop 3.3.6".
    for m in seg.techs:
        if _in_command(m, doc):
            continue
        root = doc[m.end - 1]
        for c in root.children:
            if c.dep_ == "prep" and c.lower_ in {"with", "on"}:
                for g in c.children:
                    if g.dep_ == "pobj":
                        for tgt in idx.techs_in(g):
                            rel = RUNS_ON if c.lower_ == "on" and tgt.category in {"platform", "framework"} else USES
                            add(idx.name(m), rel, tgt, method="noun_phrase")

    unique: dict[tuple, Relation] = {}
    for r in relations:
        unique.setdefault(r.key(), r)
    return list(unique.values())
