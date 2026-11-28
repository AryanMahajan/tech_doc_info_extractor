# Results

This file summarises how the Technical Document Information Extractor was tested and how well it performs. All numbers can be reproduced with the commands at the end.

## Summary

| | Development set | Held-out set |
|---|---:|---:|
| Documents | 6 | 7 |
| Macro-F1 (5 main types) | 0.970 | **0.768** |
| Technologies F1 | 0.990 | 0.857 |
| Versions F1 | 1.000 | 0.932 |
| Dependencies F1 (labelled) | 0.879 | **0.290** |
| Errors F1 (partial match) | 1.000 | 0.909 |
| Configurations F1 | 0.980 | 0.853 |
| Config value accuracy | 1.000 (24/24) | 0.833 (10/12) |

- **The held-out numbers are the ones to quote.** The extraction rules were written while looking at the development documents, so the development scores are an upper bound.
- **Precision stays high on unseen text:** ≥ 0.94 for technologies, versions, errors and configurations. Most mistakes are misses, not wrong answers.
- **Relation extraction is the weak part** (held-out F1 0.29). The causes are analysed [below](#3-error-analysis).

## 1. Test suite

```
python -m pytest --cov=tdie
59 passed, 5 xfailed  |  line coverage 97 %
```

| Test file | Tests | What it checks |
|-----------|------:|----------------|
| `test_preprocess.py` | 9 | Normalisation, sentence splitting around versions and dotted names, every loader (TXT/MD/DOCX/PDF), PDF line-wrap repair, Markdown tables and lists |
| `test_entities.py` | 17 | Knowledge base, version constraints and ranges, hyphenated and `C++17` tokens, discovering technologies missing from the knowledge base, words that need context (`requests`), errors, config values, env vars, commands, Spark keys |
| `test_pipeline.py` | 7 | Relations (conjunctions, negation, relative clauses, passives, WRITTEN_IN, RUNS_ON), command filtering, full-document structure, error-owner linking, JSON/CSV export, CLI |
| `test_evaluate.py` | 5 | P/R/F1 maths, alias-aware matching, one-to-one partial matching, gold-vs-gold = 1.0, evaluate CLI with batches |
| `test_robustness.py` | 26 | Empty, title-only and very long inputs, Unicode quotes, **format invariance**, determinism, output schema on all 13 documents, CLI edge cases, more version constraints, **5 known limitations** |

Coverage per module:

| Module | Coverage | | Module | Coverage |
|--------|---------:|-|--------|---------:|
| loader | 93 % | | relations | 97 % |
| preprocess | 97 % | | pipeline | 98 % |
| nlp | 100 % | | export | 100 % |
| entities | 97 % | | evaluate | 99 % |
| errors | 96 % | | cli | 93 % |
| config | 99 % | | **total** | **97 %** |

**Format invariance.** Four documents were run in their original TXT form and again as the DOCX/PDF files generated from them. Technologies, versions, dependencies, errors and configurations were identical in every case, so the loaders and the PDF line-wrap repair do not change the results.

**Schema checks on every document.** Every relation type is valid. Both ends of every relation appear in the technology list, and there are no self-relations. Every version has a constraint that contains it. Every error has a severity and an evidence sentence. Each document has at most one primary system. The output is valid JSON.

**Known limitations as tests.** Five problems found during held-out evaluation are recorded as `xfail(strict=True)` tests. If one gets fixed, the test starts passing and the suite fails, which is a reminder to update this list:

1. *"is **no longer** compatible with Java 11"* comes out as COMPATIBLE_WITH. Only `not`/`neg` counts as negation.
2. Verbs missing from the trigger list (*forwards events to*, *is packaged for*, *backed by*) produce no relation.
3. A whole-number version after a technology missing from the knowledge base (*Xcode 15*, *JDK 17*) is not recognised.
4. CamelCase error names without an `Error`/`Exception` suffix (`PermissionDenied`) are missed.
5. Absolute config file paths (`/etc/app/config.toml`) are missed.

## 2. Accuracy

### Protocol

- **Gold labels** were written by hand with the guidelines stored in each gold file (`data/annotations/`).
- **Held-out documents** were written after the extractor was finished and labelled before it was run on them. They came in two batches:
  - batch 1: 3 documents, evaluated in Phase 5;
  - batch 2: 4 documents, added in this round.

  Nothing was tuned on either batch.
- **Scoring:** micro-averaged precision, recall and F1 per information type. Technologies match by name, alias-aware. Versions match as (technology, version). Dependencies match as (source, relation, target) when labelled, or (source, target) when unlabelled. Errors match on the full string, exactly or partially (one contains the other, one-to-one). Configurations match as (type, name), and value accuracy is scored separately.

### Development set (6 documents)

| Type | Precision | Recall | F1 | TP | FP | FN |
|------|----------:|-------:|---:|---:|---:|---:|
| Technologies | 0.980 | 1.000 | 0.990 | 97 | 2 | 0 |
| Versions | 1.000 | 1.000 | 1.000 | 82 | 0 | 0 |
| Dependencies (labelled) | 0.981 | 0.797 | 0.879 | 51 | 1 | 13 |
| Dependencies (unlabelled) | 1.000 | 0.820 | 0.901 | 50 | 0 | 11 |
| Errors | 1.000 | 1.000 | 1.000 | 24 | 0 | 0 |
| Configurations | 1.000 | 0.961 | 0.980 | 49 | 0 | 2 |

### Held-out set (7 documents)

| Type | Precision | Recall | F1 | TP | FP | FN |
|------|----------:|-------:|---:|---:|---:|---:|
| Technologies | 0.952 | 0.779 | 0.857 | 60 | 3 | 17 |
| Versions | 1.000 | 0.873 | 0.932 | 48 | 0 | 7 |
| Dependencies (labelled) | 0.500 | 0.204 | 0.290 | 10 | 10 | 39 |
| Dependencies (unlabelled) | 0.611 | 0.229 | 0.333 | 11 | 7 | 37 |
| Errors (exact = partial) | 1.000 | 0.833 | 0.909 | 15 | 0 | 3 |
| Configurations | 0.941 | 0.780 | 0.853 | 32 | 2 | 9 |

By batch (F1):

| Batch | Tech | Versions | Deps | Errors | Config | Macro-F1 |
|-------|-----:|---------:|-----:|-------:|-------:|---------:|
| batch 1 (3 docs) | 0.861 | 0.939 | 0.231 | 0.875 | 0.812 | 0.744 |
| batch 2 (4 docs) | 0.853 | 0.926 | 0.326 | 0.941 | 0.884 | 0.786 |

The two batches score within 0.04 macro-F1 of each other, so the held-out estimate looks stable.

By document (F1):

| Document | Type | Tech | Versions | Deps | Errors | Config |
|----------|------|-----:|---------:|-----:|-------:|-------:|
| logpipe_operations_guide | operations guide | 0.87 | 1.00 | 0.46 | 0.80 | 0.80 |
| notebook_service_readme | README | 0.92 | 1.00 | 0.00 | 0.80 | 0.80 |
| mobile_build_notes | build notes | 0.78 | 0.82 | 0.00 | 1.00 | 0.86 |
| orderhub_release_notes | release notes | 0.94 | 0.94 | 0.55 | 0.67 | 0.73 |
| troubleshooting_faq | FAQ | 1.00 | 1.00 | 0.25 | 1.00 | 1.00 |
| etl_pipeline_design | design doc | 0.71 | 0.91 | 0.00 | 1.00 | 1.00 |
| edge_device_manual | device manual | 0.75 | 0.83 | 0.55 | 1.00 | 0.80 |

## 3. Error analysis

### Dependencies (39 missed, 10 spurious)

1. **Wrong primary system.** Sentences like *"The frontend is built with Vue.js"* are credited to the system the document is about, so finding that system correctly matters a lot.
   - It went wrong in 2 of 7 documents: "Notebook Service" became `Notebook` (only the first title word was taken), and "Streamline ETL Design Document" became `ETL` (an NER guess).
   - In both documents every relation got the wrong subject (dependency F1 = 0).
   - *Diagnostic:* swapping in the correct primary system raises held-out dependency F1 from **0.290 to 0.406** and macro-F1 from **0.768 to 0.797**. This is the single biggest fix available.
2. **Verbs missing from the trigger list.** *forwards to, is packaged for, ships as, backed by, executed on, land in, is drawn with, loads with, communicates over, upgrades to, moved to.* Relations are only found for listed verbs, and this is the largest source of the remaining misses.
3. **Subjects with no named system.** `mobile_build_notes` has no named product. *"The Android app depends on Retrofit"* was resolved to `Android`, giving 2 spurious relations.
4. **Unusual negation.** *"no longer compatible"* came out as COMPATIBLE_WITH.
5. **Wrong relation type.** *"based on Debian 12"* gave USES, but the gold label is RUNS_ON. *"needs Python 3.9"* inside a sentence about the CLI was credited to the device rather than to `edgesense-cli`.

### Technologies (17 missed, 3 spurious)

- **Names missing from the knowledge base** without a dotted version: `Xcode 15`, `JDK 17`, `Apollo Server 4`, `Raspberry Pi 4`, `Sentry`, `GraphQL`, `MQTT`, `Snowflake`, `Amazon S3`, `dbt`, `systemctl`, `logrotate`, `Maven` (only appears as `mvn`).
- **One-letter language** `C`: deliberately not in the knowledge base, because it is too ambiguous.
- **Spurious** (3): `Notebook` and `ETL` (the wrong primary systems above) and `PermissionDenied` (an error name taken as software).

### Versions (7 missed, 0 spurious)

Every miss belongs to a technology that was itself missed (Xcode, JDK, Apollo Server, Raspberry Pi, dbt), plus *"firmware 4.1.2"* and *"OrderHub 5.1.3"* in a heading. No version was ever attached to the wrong technology.

### Errors (3 missed, 0 spurious)

`PermissionDenied`, `413 Request Entity Too Large` (quoted, but no error keyword) and `HTTP 503 Service Unavailable` (quoted, starts with "HTTP"). Every error that was extracted was correct.

### Configurations (9 missed, 2 spurious)

- **Missed:** absolute config paths (`/etc/logpipe/logpipe.yaml`, `/etc/edgesense/config.toml`), commands for CLI tools not on the list (`systemctl`, `flask`, `java -jar`, `edgesense`, `streamline`), and dotted keys without `=`/`to` (`orderhub.cache.ttl`).
- **Value errors** (2/12): `defaults to 500` / `defaults to 50` when other words come between the key and the phrase.
- **Spurious:** `config.example.ini` read as a parameter, and `kernel_id` taken from inside an error message.

## 4. Performance

Measured on a Windows 11 laptop with Python 3.11, spaCy 3.8 and `en_core_web_sm`, on a single CPU thread.

| | |
|---|---:|
| Pipeline start-up (load spaCy model and compile 156-entry knowledge base) | 9.7 s once |
| 13 documents / 201 segments | 0.94 s |
| Average per document | 72 ms |
| Throughput | ~214 segments/s |

The slowest document is the DOCX install guide (271 ms, mostly python-docx parsing). Markdown and TXT documents take 30–70 ms.

## 5. Conclusions and next steps

1. **Entities, versions, errors and configurations work well on new documents.** Held-out F1 is 0.85–0.93, and precision is 0.94–1.00.
2. **The fix with the biggest effect is primary-system detection.** Using the longest capitalised title phrase that also appears in the body would have fixed both cases here, which is worth about +0.12 dependency F1 by the diagnostic above.
3. **Relation recall needs a learned component.** A fixed verb list does not generalise. The gold relations (113 across both sets) could seed a spaCy relation classifier, or the trigger list could be expanded with WordNet/embedding neighbours.
4. **Grow the knowledge base automatically** from package registries (PyPI, npm, Maven Central), and accept whole-number versions after names the NER marks as `PRODUCT`.
5. **The evaluation set is small.** 7 held-out documents (77 technologies, 49 relations) leave wide error bars. More held-out documents are the most useful next investment in evaluation.

## Reproduce

```bash
pip install -r requirements.txt pytest-cov
python -m spacy download en_core_web_sm
python scripts/build_samples.py

python -m pytest --cov=tdie                                   # tests + coverage
python -m tdie evaluate                                       # development set
python -m tdie evaluate --samples data/heldout \
       --gold data/annotations/gold_heldout.json -o outputs/evaluation_heldout
```

Full reports with every false positive and false negative: [`docs/evaluation/dev_report.md`](docs/evaluation/dev_report.md), [`docs/evaluation/heldout_report.md`](docs/evaluation/heldout_report.md).
