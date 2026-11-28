import json
from pathlib import Path

from tdie.evaluate import Score, _partial_score, evaluate, norm_tech

GOLD = Path(__file__).resolve().parents[1] / "data" / "annotations" / "gold.json"


def test_score_math():
    s = Score(tp=8, fp=2, fn=8)
    assert s.precision == 0.8
    assert s.recall == 0.5
    assert round(s.f1, 4) == round(2 * 0.8 * 0.5 / 1.3, 4)
    assert Score().f1 == 0.0


def test_alias_aware_tech_normalisation():
    assert norm_tech("Postgres") == norm_tech("PostgreSQL")
    assert norm_tech("C++") != norm_tech("C#")


def test_partial_error_matching_is_one_to_one():
    score, fps, fns = _partial_score(
        ["RuntimeError: CUDA out of memory on 40 GB", "TypeError"],
        ["RuntimeError: CUDA out of memory", "ValueError"],
    )
    assert (score.tp, score.fp, score.fn) == (1, 1, 1)
    assert fns == ["ValueError"]


def _as_result(doc_id, g):
    """Turn a gold record into extractor-shaped output."""
    return {
        "document": {"id": doc_id},
        "technologies": [{"name": t} for t in g["technologies"]],
        "versions": [{"technology": t, "version": v} for t, v in g["versions"]],
        "dependencies": [{"source": s, "relation": r, "target": t} for s, r, t in g["dependencies"]],
        "errors": [{"text": e} for e in g["errors"]],
        "configurations": [
            {"type": t, "name": n, "value": v[0] if isinstance(v, list) else v} for t, n, v in g["configurations"]
        ],
    }


def test_gold_against_itself_is_perfect():
    gold = {k: v for k, v in json.loads(GOLD.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    report = evaluate([_as_result(k, v) for k, v in gold.items()], gold)
    for cat, s in report["overall"].items():
        if isinstance(s, dict) and "f1" in s:
            assert s["f1"] == 1.0, cat
    assert report["overall"]["config_value_accuracy"]["accuracy"] == 1.0


def test_evaluate_cli_writes_reports_with_batches(tmp_path):
    from tdie.cli import main

    root = GOLD.parents[2]
    out = tmp_path / "eval"
    assert main(["evaluate", "--samples", str(root / "data" / "heldout"),
                 "--gold", str(root / "data" / "annotations" / "gold_heldout.json"), "-o", str(out)]) == 0
    report = json.loads((out / "evaluation.json").read_text(encoding="utf-8"))
    assert set(report["batches"]) == {"batch1", "batch2"}
    assert len(report["per_document"]) == 7
    md = (out / "evaluation_report.md").read_text(encoding="utf-8")
    assert "## Subsets" in md and "## Error analysis" in md
    assert (out / "per_document.csv").exists()
