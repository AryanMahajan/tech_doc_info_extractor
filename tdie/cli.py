"""Command-line interface.

    python -m tdie extract data/samples -o outputs
    python -m tdie extract manual.pdf --format json --print
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .export import write_csv, write_json
from .nlp import DEFAULT_MODEL


def _cmd_extract(args: argparse.Namespace) -> int:
    from .pipeline import TechDocExtractor, summarize

    extractor = TechDocExtractor(model=args.model)
    results = extractor.extract_many(args.inputs)
    if not results:
        print("No supported documents found.", file=sys.stderr)
        return 1
    out = Path(args.output)
    formats = set(args.format)
    if "json" in formats:
        for r in results:
            write_json(r, out / "json")
        summary = summarize(results)
        (out / "summary.json").parent.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if "csv" in formats:
        write_csv(results, out / "csv")
    if args.print:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))
    for r in results:
        print(
            f"{r['document']['id']:32s} tech={len(r['technologies']):3d} ver={len(r['versions']):3d} "
            f"dep={len(r['dependencies']):3d} err={len(r['errors']):3d} cfg={len(r['configurations']):3d}",
            file=sys.stderr,
        )
    print(f"Wrote {', '.join(sorted(formats))} output to {out}", file=sys.stderr)
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    from .evaluate import main as evaluate_main

    return evaluate_main(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tdie", description="Technical Document Information Extractor")
    sub = parser.add_subparsers(dest="command", required=True)

    ext = sub.add_parser("extract", help="extract structured information from documents")
    ext.add_argument("inputs", nargs="+", help="files or directories (txt, md, docx, pdf)")
    ext.add_argument("-o", "--output", default="outputs", help="output directory (default: outputs)")
    ext.add_argument("-f", "--format", nargs="+", choices=["json", "csv"], default=["json", "csv"])
    ext.add_argument("--model", default=DEFAULT_MODEL, help="spaCy model name")
    ext.add_argument("--print", action="store_true", help="also print JSON to stdout")
    ext.set_defaults(func=_cmd_extract)

    ev = sub.add_parser("evaluate", help="evaluate against gold annotations")
    ev.add_argument("--gold", default="data/annotations/gold.json")
    ev.add_argument("--samples", default="data/samples")
    ev.add_argument("-o", "--output", default="outputs/evaluation")
    ev.add_argument("--model", default=DEFAULT_MODEL)
    ev.set_defaults(func=_cmd_evaluate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
