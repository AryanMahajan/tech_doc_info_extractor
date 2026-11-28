# Evaluation

Run with:

```bash
python -m tdie evaluate                                   # development set (data/samples, gold.json)
python -m tdie evaluate --samples data/heldout \
       --gold data/annotations/gold_heldout.json -o outputs/evaluation_heldout
```

## Protocol

- **Development set**: the 6 documents in `data/samples` (TXT/MD/DOCX/PDF). The rules and knowledge base were built while looking at these documents, so these scores are an **upper bound**.
- **Held-out set**: 7 documents in `data/heldout`, in two batches (3 + 4, listed under `_batches` in `gold_heldout.json`), written after development finished. Each batch was annotated **before** the extractor was run on it, and nothing was tuned on them afterwards. These scores are the better estimate of real-world performance.
- Annotation guidelines are in the `_guidelines` field of each gold file. Precision, recall and F1 are micro-averaged over documents; see `tdie/evaluate.py` for how each type is matched.

## Results

| Type | Dev P | Dev R | Dev F1 | Held-out P | Held-out R | Held-out F1 |
|------|------:|------:|-------:|-----------:|-----------:|------------:|
| Technologies | 0.980 | 1.000 | 0.990 | 0.952 | 0.779 | 0.857 |
| Versions | 1.000 | 1.000 | 1.000 | 1.000 | 0.873 | 0.932 |
| Dependencies (labelled) | 0.981 | 0.797 | 0.879 | 0.500 | 0.204 | 0.290 |
| Dependencies (unlabelled) | 1.000 | 0.820 | 0.901 | 0.611 | 0.229 | 0.333 |
| Errors (partial match) | 1.000 | 1.000 | 1.000 | 1.000 | 0.833 | 0.909 |
| Configurations | 1.000 | 0.961 | 0.980 | 0.941 | 0.780 | 0.853 |
| Config value accuracy | 1.000 | | | 0.833 | | |
| **Macro-F1 (5 main types)** | | | **0.970** | | | **0.768** |

Held-out macro-F1 by batch: batch 1 = 0.744, batch 2 = 0.786. The full write-up is in [`../../results.md`](../../results.md).

Full reports with per-document scores and every false positive and false negative: [`dev_report.md`](dev_report.md), [`heldout_report.md`](heldout_report.md).

## What the held-out errors show

1. **Relation coverage is the main weakness (F1 0.29).** Relations are only found for trigger verbs in a fixed list. Held-out phrasings such as *forwards events to Elasticsearch*, *is packaged for Debian*, *ships as a Docker image*, *backed by SQLite* and *a Flask application* (a copula with a technology as modifier) are not in the list, so they are missed.
2. **The primary system was found wrongly twice.** For "Notebook Service" only the first title word was taken (`Notebook`), and for "Streamline ETL Design Document" an NER guess (`ETL`) won, so the subject of every relation in those documents was wrong. With the correct primary system, held-out dependency F1 would rise from 0.290 to 0.406. In `mobile_build_notes` the subject "The Android app" was resolved to `Android` through the compound rule, which created 2 spurious relations.
3. **Knowledge-base gaps.** Technologies missing from the gazetteer and not followed by a dotted version (`Xcode 15`, `JDK 17`, `Apollo Server 4`, `Sentry`, `GraphQL`, `systemctl`, `logrotate`) are missed. A version with no dot is only accepted after a known technology.
4. **Errors and configuration.** CamelCase error names without an `Error`/`Exception` suffix (`PermissionDenied`), quoted HTTP messages without an error keyword (`413 Request Entity Too Large`), absolute config paths (`/etc/logpipe/logpipe.yaml`) and unlisted CLI tools (`systemctl`, `flask`) are missed. `key ... defaults to 500` with words in between does not get a value.

## Next steps

- Learn relation triggers from data (for example, train a spaCy relation classifier on the annotated pairs) instead of keeping a fixed verb list.
- Take the primary system from the longest capitalised title phrase found in the body.
- Grow the gazetteer automatically from package registries (PyPI, npm, Maven) and accept an integer version after unknown names that the NER marks as `PRODUCT`.
- Annotate more held-out documents. With 7 documents the held-out scores still have wide error bars.
