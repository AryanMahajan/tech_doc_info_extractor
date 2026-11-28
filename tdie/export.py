"""Write extraction results to JSON and CSV (via pandas)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

TABLES = {
    "technologies": ["name", "category", "mentions", "versions", "is_primary", "sources", "sections"],
    "versions": ["technology", "version", "constraint", "method", "section", "evidence"],
    "dependencies": ["source", "relation", "target", "target_version", "target_constraint", "method", "section", "evidence"],
    "errors": ["type", "severity", "message", "text", "technology", "section", "evidence"],
    "configurations": ["type", "name", "value", "technology", "section", "evidence"],
}


def to_frames(results: list[dict]) -> dict[str, pd.DataFrame]:
    frames = {}
    for table, columns in TABLES.items():
        rows = []
        for r in results:
            for item in r[table]:
                row = {"document": r["document"]["id"]}
                for col in columns:
                    val = item.get(col)
                    row[col] = "; ".join(map(str, val)) if isinstance(val, list) else val
                rows.append(row)
        frames[table] = pd.DataFrame(rows, columns=["document", *columns])
    return frames


def write_json(result: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{result['document']['id']}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_csv(results: list[dict], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for table, frame in to_frames(results).items():
        path = out_dir / f"{table}.csv"
        frame.to_csv(path, index=False, encoding="utf-8")
        paths.append(path)
    return paths
