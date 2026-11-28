import json
from pathlib import Path

import pytest

from tdie.cli import main
from tdie.export import to_frames
from tdie.pipeline import TechDocExtractor, summarize

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


@pytest.fixture(scope="module")
def extractor():
    return TechDocExtractor()


def rels(result):
    return {(d["source"], d["relation"], d["target"]) for d in result["dependencies"]}


def test_relations_from_text(extractor):
    result = extractor.extract_text(
        "Acme Server Guide\n\n"
        "Acme Server 2.0.1 depends on Django 4.2 and Celery 5.3. "
        "It is not compatible with Django 5.0 or later. "
        "PyTorch Lightning 2.1 requires PyTorch 1.13 or newer.",
        doc_id="acme",
    )
    assert result["primary_system"] == "Acme Server"
    found = rels(result)
    assert ("Acme Server", "REQUIRES", "Django") in found
    assert ("Acme Server", "REQUIRES", "Celery") in found
    assert ("Acme Server", "INCOMPATIBLE_WITH", "Django") in found
    assert ("PyTorch Lightning", "REQUIRES", "PyTorch") in found


def test_passive_and_written_in(extractor):
    result = extractor.extract_text(
        "Widget Manual\n\nWidget is a toolkit written in C++ that is built on OpenCV 4.8. "
        "A running PostgreSQL 14 instance is required. Widget runs on Ubuntu 22.04.",
        doc_id="widget",
    )
    found = rels(result)
    assert ("Widget", "WRITTEN_IN", "C++") in found
    assert ("Widget", "REQUIRES", "PostgreSQL") in found
    assert ("Widget", "RUNS_ON", "Ubuntu") in found


def test_commands_do_not_create_relations(extractor):
    result = extractor.extract_text("Tool Guide\n\nTool installs using pip install tool==1.0.", doc_id="t")
    assert not any(d["target"] == "pip" for d in result["dependencies"])
    assert {"technology": "Tool", "version": "1.0"}.items() <= next(
        v for v in result["versions"] if v["method"] == "command"
    ).items()


def test_full_document_structure(extractor):
    result = extractor.extract(SAMPLES / "install_guide_dataflow.docx")
    assert set(result) >= {"document", "technologies", "versions", "dependencies", "errors", "configurations"}
    assert result["primary_system"] == "DataFlow Server"
    names = {t["name"] for t in result["technologies"]}
    assert {"Python", "Django", "PostgreSQL", "Redis"} <= names
    cfg = {(c["type"], c["name"]): c for c in result["configurations"]}
    assert cfg[("env_var", "REDIS_PORT")]["value"] == "6379"
    assert cfg[("env_var", "REDIS_PORT")]["technology"] == "Redis"
    json.dumps(result)  # must be serialisable


def test_error_owner_from_dotted_path(extractor):
    result = extractor.extract(SAMPLES / "incident_report_cluster.pdf")
    owners = {e["type"]: e["technology"] for e in result["errors"]}
    assert owners["java.lang.OutOfMemoryError"] == "Apache Spark"  # sentence context: "the Spark driver logged"
    assert owners["org.apache.spark.SparkException"] == "Apache Spark"


def test_export_frames_and_summary(extractor):
    results = extractor.extract_many([SAMPLES])
    frames = to_frames(results)
    assert set(frames) == {"technologies", "versions", "dependencies", "errors", "configurations"}
    assert frames["technologies"]["document"].nunique() == len(results)
    summary = summarize(results)
    assert summary["documents"] == len(results) >= 6


def test_cli_writes_outputs(tmp_path):
    assert main(["extract", str(SAMPLES / "shopfront_readme.md"), "-o", str(tmp_path)]) == 0
    assert (tmp_path / "json" / "shopfront_readme.json").exists()
    assert (tmp_path / "csv" / "dependencies.csv").exists()
    assert (tmp_path / "summary.json").exists()
