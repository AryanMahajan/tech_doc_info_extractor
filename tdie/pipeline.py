"""End-to-end extraction pipeline.

    load -> preprocess -> spaCy analysis -> entities / errors / configs -> relations -> structure

Usage::

    from tdie.pipeline import TechDocExtractor
    result = TechDocExtractor().extract("data/samples/install_guide_dataflow.docx")
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

from . import __version__
from .config import ConfigItem, extract_configs
from .entities import AnalyzedSegment, analyze_segment, canonical_names, command_pins
from .errors import ErrorMention, dedupe_errors, extract_errors
from .loader import SUPPORTED_EXTENSIONS, load_document
from .nlp import DEFAULT_MODEL, build_nlp, get_knowledge_base
from .preprocess import ProcessedDocument, preprocess
from .relations import extract_relations

_RELEASE_RE = re.compile(r"\b(?:[Vv]ersion|[Rr]elease)\s+v?(\d+(?:\.\d+)+)\b")
_GENERIC_TITLE_WORDS = {
    "the", "a", "an", "user", "users", "installation", "install", "guide", "manual", "reference", "report",
    "incident", "introduction", "overview", "efficient", "how", "getting", "started", "api", "rest", "web",
    "documentation", "readme", "release", "notes", "system", "technical", "analysis", "towards", "using",
}


class TechDocExtractor:
    def __init__(self, model: str = DEFAULT_MODEL):
        self.model = model
        self.nlp = build_nlp(model)
        self.kb = get_knowledge_base()

    # ------------------------------------------------------------------ public API
    def extract(self, path: str | Path) -> dict:
        return self.extract_processed(preprocess(load_document(path)))

    def extract_text(self, text: str, doc_id: str = "text") -> dict:
        from .loader import RawDocument, _load_plain

        return self.extract_processed(preprocess(RawDocument(doc_id, "<text>", "txt", _load_plain(text))))

    def extract_many(self, paths: list[str | Path]) -> list[dict]:
        files: list[Path] = []
        for p in map(Path, paths):
            if p.is_dir():
                files.extend(sorted(f for f in p.iterdir() if f.suffix.lower() in SUPPORTED_EXTENSIONS))
            else:
                files.append(p)
        return [self.extract(f) for f in files]

    # ------------------------------------------------------------------ internals
    def extract_processed(self, doc: ProcessedDocument) -> dict:
        texts = [s.text for s in doc.segments]
        analyzed: list[AnalyzedSegment] = [
            analyze_segment(sp_doc, s.index, s.kind, s.section)
            for s, sp_doc in zip(doc.segments, self.nlp.pipe(texts, batch_size=64))
        ]
        canon = canonical_names(analyzed)
        primary = self._primary_system(doc, analyzed, canon)
        if primary:
            canon.setdefault(primary.lower(), primary)

        errors: list[ErrorMention] = []
        configs: list[ConfigItem] = []
        for s in doc.segments:
            errors.extend(extract_errors(s.text, s.kind, s.index))
            configs.extend(extract_configs(s.text, s.kind, s.index))
        errors = dedupe_errors(errors)

        relations = []
        for seg in analyzed:
            relations.extend(extract_relations(seg, canon, primary))
        seen = set()
        relations = [r for r in relations if not (r.key() in seen or seen.add(r.key()))]

        seg_by_index = {s.index: s for s in doc.segments}
        technologies = self._technologies(analyzed, canon, primary, doc)
        tech_lookup = self._tech_lookup(technologies)

        return {
            "document": {
                "id": doc.doc_id,
                "source": doc.source,
                "format": doc.fmt,
                "title": doc.title,
                "sections": doc.sections,
                "segments": len(doc.segments),
            },
            "primary_system": primary,
            "technologies": technologies,
            "versions": self._versions(analyzed, canon, doc, tech_lookup, primary),
            "dependencies": [r.to_dict() for r in relations],
            "errors": [self._error_record(e, seg_by_index, analyzed, canon, tech_lookup, primary) for e in errors],
            "configurations": [self._config_record(c, seg_by_index, tech_lookup) for c in configs],
            "metadata": {"extractor_version": __version__, "spacy_model": self.model},
        }

    def _primary_system(self, doc: ProcessedDocument, analyzed: list[AnalyzedSegment], canon: dict) -> str | None:
        """The system the document is about: a discovered technology named in the title,
        else the leading title word if it recurs in the body."""
        title = doc.title
        discovered = Counter(
            canon.get(m.name.lower(), m.name) for s in analyzed for m in s.techs if m.source != "gazetteer"
        )
        for name, _ in discovered.most_common():
            if name.lower() in title.lower():
                return name
        words = re.findall(r"[A-Za-z][\w.+-]*", title)
        if not words:
            return None
        first = words[0]
        if first.lower() in _GENERIC_TITLE_WORDS or first in self.kb:
            return None
        body_hits = sum(len(re.findall(rf"\b{re.escape(first)}\b", s.text)) for s in doc.segments)
        return first if body_hits >= 1 else None

    def _technologies(self, analyzed, canon, primary, doc) -> list[dict]:
        agg: dict[str, dict] = {}
        for seg in analyzed:
            for m in seg.techs:
                name = canon.get(m.name.lower(), m.name)
                entry = agg.setdefault(name, {
                    "name": name, "category": m.category, "mentions": 0,
                    "versions": [], "sources": set(), "sections": [],
                })
                entry["mentions"] += 1
                entry["sources"].add(m.source)
                if m.version and m.version not in entry["versions"]:
                    entry["versions"].append(m.version)
                if seg.section not in entry["sections"]:
                    entry["sections"].append(seg.section)
        if primary and primary not in agg:
            mentions = sum(len(re.findall(rf"\b{re.escape(primary)}\b", s.text)) for s in doc.segments)
            agg[primary] = {"name": primary, "category": "software", "mentions": mentions, "versions": [],
                            "sources": {"title"}, "sections": []}
        out = []
        for entry in sorted(agg.values(), key=lambda e: (-e["mentions"], e["name"].lower())):
            entry["sources"] = sorted(entry["sources"])
            entry["is_primary"] = entry["name"] == primary
            out.append(entry)
        return out

    @staticmethod
    def _tech_lookup(technologies: list[dict]) -> dict[str, str]:
        kb = get_knowledge_base()
        lookup: dict[str, str] = {}
        for t in technologies:
            name = t["name"]
            lookup[name.lower()] = name
            lookup[name.split()[0].lower()] = lookup.get(name.split()[0].lower(), name)
            compact = re.sub(r"[^a-z0-9]", "", name.lower())
            lookup.setdefault(compact, name)
        for alias, canonical in kb._by_lower.items():
            if canonical.lower() in lookup:
                lookup.setdefault(alias, canonical)
        return lookup

    def _versions(self, analyzed, canon, doc, tech_lookup, primary) -> list[dict]:
        out, seen = [], set()
        for seg in analyzed:
            for m in seg.techs:
                if not m.version:
                    continue
                name = canon.get(m.name.lower(), m.name)
                key = (name.lower(), m.version, m.constraint)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"technology": name, "version": m.version, "constraint": m.constraint,
                            "evidence": seg.text, "section": seg.section, "segment": seg.index, "method": "linked"})
        for s in doc.segments:
            for pkg, op, ver in command_pins(s.text):
                name = tech_lookup.get(pkg.lower()) or tech_lookup.get(re.sub(r"[^a-z0-9]", "", pkg.lower())) or pkg
                key = (name.lower(), ver, f"{op}{ver}")
                if key in seen:
                    continue
                seen.add(key)
                out.append({"technology": name, "version": ver, "constraint": f"{op}{ver}",
                            "evidence": s.text, "section": s.section, "segment": s.index, "method": "command"})
        # Release statements without a named technology ("Version 2.4.0 added webhooks")
        # describe the documented system itself.
        if primary:
            for s in doc.segments:
                for m in _RELEASE_RE.finditer(s.text):
                    before = s.text[: m.start()].split()
                    if before and before[-1].lower().strip("(,") in tech_lookup:
                        continue
                    ver = m.group(1)
                    key = (primary.lower(), ver, f"=={ver}")
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({"technology": primary, "version": ver, "constraint": f"=={ver}",
                                "evidence": s.text, "section": s.section, "segment": s.index, "method": "release"})
        return out

    @staticmethod
    def _owner_from_identifier(identifier: str, tech_lookup: dict[str, str]) -> str | None:
        for part in re.split(r"[._]", identifier):
            if part.lower() in {"org", "com", "io", "errors", "exceptions", "utils", "db", "lang"}:
                continue
            hit = tech_lookup.get(part.lower())
            if hit:
                return hit
        return None

    def _error_record(self, e: ErrorMention, segs, analyzed, canon, tech_lookup, primary) -> dict:
        rec = e.to_dict()
        owner = None
        if "." in e.error_type:
            owner = self._owner_from_identifier(e.error_type, tech_lookup)
        if owner is None:
            techs = analyzed[e.segment].techs
            owner = canon.get(techs[0].name.lower(), techs[0].name) if techs else None
        if owner is None and e.error_type.startswith("HTTP"):
            owner = primary  # status codes in an API reference belong to the documented service
        rec["technology"] = owner
        rec["section"] = segs[e.segment].section
        rec["evidence"] = segs[e.segment].text
        return rec

    def _config_record(self, c: ConfigItem, segs, tech_lookup) -> dict:
        rec = c.to_dict()
        owner = None
        if c.config_type in {"env_var", "parameter"}:
            first = re.split(r"[._]", c.name)[0].lower()
            owner = tech_lookup.get(first) if len(first) > 2 else None
        elif c.config_type == "command":
            owner = tech_lookup.get(c.name.split()[0].lower()) or (
                tech_lookup.get(c.name.split()[1].lower()) if c.name.startswith("sudo ") else None
            )
        rec["technology"] = owner
        rec["section"] = segs[c.segment].section
        rec["evidence"] = segs[c.segment].text
        return rec


def summarize(results: list[dict]) -> dict:
    """Corpus-level statistics across many extraction results."""
    totals = defaultdict(int)
    tech_docs: dict[str, set] = defaultdict(set)
    for r in results:
        for key in ("technologies", "versions", "dependencies", "errors", "configurations"):
            totals[key] += len(r[key])
        for t in r["technologies"]:
            tech_docs[t["name"]].add(r["document"]["id"])
    top = sorted(tech_docs.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:15]
    return {
        "documents": len(results),
        "totals": dict(totals),
        "most_common_technologies": [{"name": n, "documents": len(d)} for n, d in top],
    }
