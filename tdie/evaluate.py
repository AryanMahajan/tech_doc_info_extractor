"""Evaluation against manually annotated gold labels.

For every information type the extractor's output is reduced to a set of comparable
keys and scored with precision, recall and F1 (micro-averaged over the corpus and also
reported per document):

=================  ===================================================  ==========================
Type               Key                                                  Matching
=================  ===================================================  ==========================
technologies       name                                                 normalised, alias-aware
versions           (technology, version)                                normalised
dependencies       (source, relation, target)  [labelled]               normalised
dependencies       (source, target)            [unlabelled]             normalised
errors             full error string                                    exact and partial (overlap)
configurations     (type, name)                                         normalised
=================  ===================================================  ==========================

For configurations, *value accuracy* is also reported over correctly identified items
whose gold value is not null.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .nlp import get_knowledge_base

CATEGORIES = ["technologies", "versions", "dependencies", "dependencies_unlabelled", "errors",
              "errors_partial", "configurations"]


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", str(text).lower())


def norm_tech(name: str) -> str:
    info = get_knowledge_base().lookup(name)
    return norm(info.name if info else name)


@dataclass
class Score:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def __iadd__(self, other: "Score") -> "Score":
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn
        return self


def _set_score(pred: set, gold: set) -> tuple[Score, set, set]:
    tp = pred & gold
    return Score(len(tp), len(pred - gold), len(gold - pred)), pred - gold, gold - pred


def _partial_score(pred: list[str], gold: list[str]) -> tuple[Score, list, list]:
    """One-to-one greedy matching where one normalised string contains the other."""
    pred_n = [(p, norm(p)) for p in dict.fromkeys(pred)]
    unmatched_pred = list(pred_n)
    missed = []
    tp = 0
    for g in dict.fromkeys(gold):
        gn = norm(g)
        hit = next((p for p in unmatched_pred if gn and p[1] and (gn in p[1] or p[1] in gn)), None)
        if hit:
            tp += 1
            unmatched_pred.remove(hit)
        else:
            missed.append(g)
    return Score(tp, len(unmatched_pred), len(missed)), [p for p, _ in unmatched_pred], missed


# --------------------------------------------------------------------------- key builders
def pred_keys(result: dict) -> dict[str, set | list]:
    return {
        "technologies": {norm_tech(t["name"]) for t in result["technologies"]},
        "versions": {(norm_tech(v["technology"]), v["version"].lower()) for v in result["versions"]},
        "dependencies": {(norm_tech(d["source"]), d["relation"], norm_tech(d["target"])) for d in result["dependencies"]},
        "dependencies_unlabelled": {(norm_tech(d["source"]), norm_tech(d["target"])) for d in result["dependencies"]},
        "errors": {norm(e["text"]) for e in result["errors"]},
        "errors_partial": [e["text"] for e in result["errors"]],
        "configurations": {(c["type"], norm(c["name"])) for c in result["configurations"]},
    }


def gold_keys(gold: dict) -> dict[str, set | list]:
    return {
        "technologies": {norm_tech(t) for t in gold["technologies"]},
        "versions": {(norm_tech(t), v.lower()) for t, v in gold["versions"]},
        "dependencies": {(norm_tech(s), r, norm_tech(t)) for s, r, t in gold["dependencies"]},
        "dependencies_unlabelled": {(norm_tech(s), norm_tech(t)) for s, _, t in gold["dependencies"]},
        "errors": {norm(e) for e in gold["errors"]},
        "errors_partial": list(gold["errors"]),
        "configurations": {(t, norm(n)) for t, n, _ in gold["configurations"]},
    }


def value_accuracy(result: dict, gold: dict) -> tuple[int, int, list]:
    predicted: dict[tuple, set] = {}
    for c in result["configurations"]:
        predicted.setdefault((c["type"], norm(c["name"])), set()).add(norm(c["value"]) if c["value"] else "")
    correct = total = 0
    wrong = []
    for ctype, name, value in gold["configurations"]:
        key = (ctype, norm(name))
        if value is None or key not in predicted:
            continue
        accepted = {norm(v) for v in (value if isinstance(value, list) else [value])}
        total += 1
        if predicted[key] & accepted:
            correct += 1
        else:
            wrong.append({"name": name, "gold": value, "predicted": sorted(predicted[key])})
    return correct, total, wrong


# --------------------------------------------------------------------------- driver
def evaluate(results: list[dict], gold: dict) -> dict:
    micro = {c: Score() for c in CATEGORIES}
    per_doc: list[dict] = []
    errors_analysis: dict[str, dict] = {}
    v_correct = v_total = 0
    for result in results:
        doc_id = result["document"]["id"]
        if doc_id not in gold:
            continue
        p, g = pred_keys(result), gold_keys(gold[doc_id])
        row = {"document": doc_id}
        analysis = {}
        for cat in CATEGORIES:
            if cat == "errors_partial":
                score, fps, fns = _partial_score(p[cat], g[cat])
            else:
                score, fps, fns = _set_score(p[cat], g[cat])
            micro[cat] += score
            row[f"{cat}_p"], row[f"{cat}_r"], row[f"{cat}_f1"] = score.precision, score.recall, score.f1
            if cat in {"technologies", "versions", "dependencies", "errors_partial", "configurations"}:
                analysis[cat] = {"false_positives": sorted(map(str, fps)), "false_negatives": sorted(map(str, fns))}
        c, t, wrong = value_accuracy(result, gold[doc_id])
        v_correct, v_total = v_correct + c, v_total + t
        analysis["config_value_errors"] = wrong
        per_doc.append(row)
        errors_analysis[doc_id] = analysis

    overall = {
        cat: {"precision": s.precision, "recall": s.recall, "f1": s.f1, "tp": s.tp, "fp": s.fp, "fn": s.fn}
        for cat, s in micro.items()
    }
    overall["config_value_accuracy"] = {"correct": v_correct, "total": v_total,
                                        "accuracy": v_correct / v_total if v_total else 0.0}
    macro_f1 = sum(overall[c]["f1"] for c in ["technologies", "versions", "dependencies", "errors_partial", "configurations"]) / 5
    overall["macro_f1_main"] = macro_f1
    return {"overall": overall, "per_document": per_doc, "analysis": errors_analysis}


LABELS = {
    "technologies": "Technologies",
    "versions": "Versions",
    "dependencies": "Dependencies (labelled)",
    "dependencies_unlabelled": "Dependencies (unlabelled)",
    "errors": "Errors (exact)",
    "errors_partial": "Errors (partial)",
    "configurations": "Configurations",
}


def render_markdown(report: dict) -> str:
    o = report["overall"]
    lines = [
        "# Evaluation Report",
        "",
        f"Documents evaluated: **{len(report['per_document'])}**  ",
        f"Macro-F1 over the five main types (technologies, versions, dependencies, errors (partial), configurations): **{o['macro_f1_main']:.3f}**",
        "",
        "## Overall (micro-averaged)",
        "",
        "| Type | Precision | Recall | F1 | TP | FP | FN |",
        "|------|----------:|-------:|---:|---:|---:|---:|",
    ]
    for cat in CATEGORIES:
        s = o[cat]
        lines.append(f"| {LABELS[cat]} | {s['precision']:.3f} | {s['recall']:.3f} | {s['f1']:.3f} | {s['tp']} | {s['fp']} | {s['fn']} |")
    va = o["config_value_accuracy"]
    lines += ["", f"Configuration value accuracy (on correctly identified items with a gold value): "
              f"**{va['accuracy']:.3f}** ({va['correct']}/{va['total']})", "",
              "## F1 per document", "",
              "| Document | Tech | Versions | Deps | Errors (partial) | Config |",
              "|----------|-----:|---------:|-----:|-----------------:|-------:|"]
    for row in report["per_document"]:
        lines.append(
            f"| {row['document']} | {row['technologies_f1']:.2f} | {row['versions_f1']:.2f} | {row['dependencies_f1']:.2f} "
            f"| {row['errors_partial_f1']:.2f} | {row['configurations_f1']:.2f} |"
        )
    if report.get("batches"):
        lines += ["", "## Subsets", "", "| Subset | Tech | Versions | Deps | Errors (partial) | Config | Macro-F1 |",
                  "|--------|-----:|---------:|-----:|-----------------:|-------:|---------:|"]
        for name, b in report["batches"].items():
            lines.append(
                f"| {name} | {b['technologies']['f1']:.2f} | {b['versions']['f1']:.2f} | {b['dependencies']['f1']:.2f} "
                f"| {b['errors_partial']['f1']:.2f} | {b['configurations']['f1']:.2f} | {b['macro_f1_main']:.3f} |"
            )
    lines += ["", "## Error analysis", ""]
    for doc_id, analysis in report["analysis"].items():
        lines.append(f"### {doc_id}")
        for cat, label in [("technologies", "Technologies"), ("versions", "Versions"), ("dependencies", "Dependencies"),
                           ("errors_partial", "Errors"), ("configurations", "Configurations")]:
            fp, fn = analysis[cat]["false_positives"], analysis[cat]["false_negatives"]
            if fp or fn:
                lines.append(f"- **{label}**: missed {len(fn)}{': ' + ', '.join(f'`{x}`' for x in fn) if fn else ''}; "
                             f"spurious {len(fp)}{': ' + ', '.join(f'`{x}`' for x in fp) if fp else ''}")
        for w in analysis["config_value_errors"]:
            lines.append(f"- **Config value** `{w['name']}`: gold `{w['gold']}`, predicted `{w['predicted']}`")
        lines.append("")
    return "\n".join(lines)


def main(args) -> int:
    from .pipeline import TechDocExtractor

    raw_gold = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    gold = {k: v for k, v in raw_gold.items() if not k.startswith("_")}
    results = TechDocExtractor(model=args.model).extract_many([args.samples])
    report = evaluate(results, gold)
    # Optional named subsets of documents, e.g. annotation batches.
    report["batches"] = {
        name: evaluate([r for r in results if r["document"]["id"] in ids], {k: gold[k] for k in ids if k in gold})["overall"]
        for name, ids in raw_gold.get("_batches", {}).items()
    }
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out / "evaluation_report.md").write_text(render_markdown(report), encoding="utf-8")
    pd.DataFrame(report["per_document"]).round(3).to_csv(out / "per_document.csv", index=False)
    o = report["overall"]
    for cat in CATEGORIES:
        s = o[cat]
        print(f"{LABELS[cat]:28s} P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f}")
    print(f"{'Config value accuracy':28s} {o['config_value_accuracy']['accuracy']:.3f}")
    print(f"{'Macro-F1 (main types)':28s} {o['macro_f1_main']:.3f}")
    for name, b in report["batches"].items():
        print(f"{'Macro-F1 ' + name:28s} {b['macro_f1_main']:.3f}")
    print(f"Report written to {out / 'evaluation_report.md'}")
    return 0
