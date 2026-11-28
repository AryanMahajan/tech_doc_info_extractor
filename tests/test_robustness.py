"""Robustness, consistency and regression tests for the full pipeline."""
import json
from pathlib import Path

import pytest

from tdie.cli import main
from tdie.evaluate import pred_keys
from tdie.pipeline import TechDocExtractor

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SAMPLES = ROOT / "data" / "samples"
HELDOUT = ROOT / "data" / "heldout"
REQUIRED = {"document", "primary_system", "technologies", "versions", "dependencies", "errors", "configurations", "metadata"}


@pytest.fixture(scope="module")
def extractor():
    return TechDocExtractor()


@pytest.fixture(scope="module")
def all_results(extractor):
    return extractor.extract_many([SAMPLES, HELDOUT])


# ----------------------------------------------------------------- degenerate inputs
@pytest.mark.parametrize("content", ["", "\n\n\n", "Title Only", "lorem ipsum dolor sit amet. " * 200])
def test_degenerate_text_does_not_crash(extractor, tmp_path, content):
    f = tmp_path / "doc.txt"
    f.write_text(content, encoding="utf-8")
    result = extractor.extract(f)
    assert REQUIRED <= set(result)
    assert result["dependencies"] == [] and result["errors"] == []


def test_empty_markdown_and_unicode(extractor, tmp_path):
    f = tmp_path / "u.md"
    f.write_text("# Guide\n\nIf you see “TypeError: x is undefined”, upgrade Node.js 20.", encoding="utf-8")
    result = extractor.extract(f)
    assert [e["text"] for e in result["errors"]] == ["TypeError: x is undefined"]
    assert ("Node.js", "20") in {(v["technology"], v["version"]) for v in result["versions"]}


def test_very_long_line(extractor):
    text = "Doc\n\n" + ", ".join(f"Django 4.{i}" for i in range(300)) + "."
    result = extractor.extract_text(text)
    assert {t["name"] for t in result["technologies"]} == {"Django"}


# ----------------------------------------------------------------- consistency
@pytest.mark.parametrize(
    "stem,ext",
    [("install_guide_dataflow", "docx"), ("software_manual_visionkit", "docx"),
     ("research_paper_excerpt", "pdf"), ("incident_report_cluster", "pdf")],
)
def test_format_invariance(extractor, stem, ext):
    """The same document gives the same extraction from TXT, DOCX and PDF."""
    from_txt = pred_keys(extractor.extract(RAW / f"{stem}.txt"))
    from_fmt = pred_keys(extractor.extract(SAMPLES / f"{stem}.{ext}"))
    for key in ("technologies", "versions", "dependencies", "errors", "configurations"):
        assert from_txt[key] == from_fmt[key], key


def test_deterministic(extractor):
    a = extractor.extract(SAMPLES / "shopfront_readme.md")
    b = extractor.extract(SAMPLES / "shopfront_readme.md")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ----------------------------------------------------------------- output schema
def test_output_schema_and_evidence(all_results):
    relations = {"REQUIRES", "USES", "WRITTEN_IN", "RUNS_ON", "COMPATIBLE_WITH", "INCOMPATIBLE_WITH"}
    for r in all_results:
        assert REQUIRED <= set(r)
        json.dumps(r)
        names = {t["name"] for t in r["technologies"]}
        for t in r["technologies"]:
            assert t["mentions"] >= 1 and t["category"]
        for d in r["dependencies"]:
            assert d["relation"] in relations
            assert d["source"] in names and d["target"] in names
            assert d["source"] != d["target"]
        for e in r["errors"]:
            assert e["severity"] in {"error", "warning"}
            assert e["evidence"]
        for c in r["configurations"]:
            assert c["type"] in {"env_var", "parameter", "command", "config_file"}
        for v in r["versions"]:
            assert v["version"][0].isdigit()
            assert v["constraint"] and v["version"] in v["constraint"]


def test_at_most_one_primary(all_results):
    for r in all_results:
        assert sum(t["is_primary"] for t in r["technologies"]) <= 1


# ----------------------------------------------------------------- CLI
def test_cli_no_documents(tmp_path):
    (tmp_path / "notes.xyz").write_text("x")
    assert main(["extract", str(tmp_path), "-o", str(tmp_path / "out")]) == 1


def test_cli_csv_only(tmp_path):
    out = tmp_path / "out"
    assert main(["extract", str(SAMPLES / "api_reference_payments.md"), "-o", str(out), "-f", "csv"]) == 0
    assert (out / "csv" / "errors.csv").exists()
    assert not (out / "json").exists()


# ----------------------------------------------------------------- more extractor cases
@pytest.mark.parametrize(
    "sentence,tech,constraint",
    [
        ("It needs at least Python 3.10.", "Python", ">=3.10"),
        ("Tested on Ubuntu 22.04 only.", "Ubuntu", "==22.04"),
        ("Use Node.js 14 or earlier.", "Node.js", "<=14"),
        ("Requires Java 17+ to build.", "Java", ">=17"),
        ("Built with React version 18.2.", "React", "==18.2"),
    ],
)
def test_more_version_constraints(extractor, sentence, tech, constraint):
    result = extractor.extract_text("Doc\n\n" + sentence)
    assert (tech, constraint) in {(v["technology"], v["constraint"]) for v in result["versions"]}


def test_relation_through_relative_clause_and_conjunction(extractor):
    result = extractor.extract_text(
        "Kit Guide\n\nKit 1.0.0 uses Redis 7.0 and requires PostgreSQL 15, which depends on OpenSSL 3.0."
    )
    rels = {(d["source"], d["relation"], d["target"]) for d in result["dependencies"]}
    assert ("Kit", "USES", "Redis") in rels
    assert ("Kit", "REQUIRES", "PostgreSQL") in rels


# ----------------------------------------------------------------- known limitations
# Found during held-out evaluation. strict=True makes the suite fail once one is fixed,
# so the list stays accurate.
@pytest.mark.xfail(strict=True, reason="'no longer compatible' negation is not detected")
def test_known_limitation_no_longer_negation(extractor):
    r = extractor.extract_text("Hub Notes\n\nHub 2.0.0 is no longer compatible with Java 11.")
    assert ("Hub", "INCOMPATIBLE_WITH", "Java") in {(d["source"], d["relation"], d["target"]) for d in r["dependencies"]}


@pytest.mark.xfail(strict=True, reason="trigger verb lexicon does not include 'forward'")
def test_known_limitation_unlisted_trigger_verb(extractor):
    r = extractor.extract_text("Pipe Guide\n\nPipe 1.0.0 forwards events to Elasticsearch 8.10.")
    assert any(d["target"] == "Elasticsearch" for d in r["dependencies"])


@pytest.mark.xfail(strict=True, reason="integer version after an unknown name is not linked")
def test_known_limitation_integer_version_unknown_tech(extractor):
    r = extractor.extract_text("Notes\n\nThe iOS client needs Xcode 15.")
    assert "Xcode" in {t["name"] for t in r["technologies"]}


@pytest.mark.xfail(strict=True, reason="CamelCase errors without Error/Exception suffix are missed")
def test_known_limitation_camelcase_error(extractor):
    r = extractor.extract_text("Notes\n\nA PermissionDenied error at startup means the file is unreadable.")
    assert "PermissionDenied" in [e["type"] for e in r["errors"]]


@pytest.mark.xfail(strict=True, reason="absolute config file paths are not matched")
def test_known_limitation_absolute_config_path(extractor):
    r = extractor.extract_text("Notes\n\nEdit /etc/app/config.toml before starting.")
    assert "/etc/app/config.toml" in [c["name"] for c in r["configurations"]]
