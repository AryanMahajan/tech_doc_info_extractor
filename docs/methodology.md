# Methodology

This document describes the design choices behind each stage of the pipeline.

## 1. Dataset

There was no public corpus with the required annotations (technology, version, dependency, error and configuration labels in the same documents), so a small corpus was written to cover the document types in the brief:

| Document | Type | Format in corpus |
|----------|------|------------------|
| install_guide_dataflow | installation guide | DOCX |
| api_reference_payments | API reference | Markdown |
| research_paper_excerpt | research paper | PDF |
| incident_report_cluster | system / incident report | PDF |
| software_manual_visionkit | software manual | DOCX |
| shopfront_readme | project README | Markdown |

`scripts/build_samples.py` converts the plain-text sources in `data/raw/` to DOCX and PDF so every loader is exercised. Three more documents in `data/heldout/` are used only for testing.

## 2. Text extraction and preprocessing

**Loaders** produce *typed blocks*. Code, list items and table rows are kept apart from prose because they are handled differently later. For example, a code line is always a command and is never sentence-split, and a table row `404 | Not Found` becomes an HTTP error.

- **PDF** (PyMuPDF): `page.get_text("blocks")` returns paragraph-like blocks. Wrapped lines are joined and words hyphenated across lines are repaired.
- **DOCX** (python-docx): paragraph styles give headings (`Heading n`, `Title`), code (`No Spacing`) and list items. Tables are read row by row.
- **Markdown**: headings, fenced and indented code, list items and pipe tables are parsed. Table separator rows are dropped.
- **Plain text**: blank-line paragraphs. Indented blocks are treated as code, and short title-case lines as headings.

**Normalisation** applies NFKC and maps typographic quotes and dashes to ASCII. This matters because error messages are matched on `"..."`.

**Sentence splitting** uses NLTK's Punkt algorithm with a hand-written abbreviation list. Technical prose breaks generic splitters (`Django 4.2.1.`, `set spark.driver.memory=2g`, `e.g. config.yaml`), so every dot between two word characters is swapped for a placeholder before splitting and restored afterwards.

## 3. Entity recognition

### Technologies

1. **Gazetteer → EntityRuler.** `technologies.json` holds 156 canonical names in 7 categories, with aliases. Each alias is tokenised with the same tokenizer as the pipeline and becomes a token pattern: `LOWER` by default, `ORTH` for names that are also English words (`Go`, `Click`, `Express`, `Spring`). The ruler runs **before** the statistical NER, so the NER does not overwrite these spans. Entries marked `needs_context` (e.g. `requests`) are kept only when followed by a version or by *library*/*package*, or when they appear inside a command. This stops *100 requests per minute* from being tagged.
2. **Tokenizer change.** spaCy's default infix rule splits `scikit-learn` and `paylink-python` at the hyphen, which created false `Python` matches. That rule is removed. `C++17` is split into `C++` and `17` with special cases.
3. **Pattern discovery.** A sequence of up to 3 capitalised, CamelCase or hyphenated-lowercase tokens directly before a dotted version (`DataFlow Server 3.2.1`, `paylink-python 1.7.0`), or before a kind noun (*framework, library, SDK, toolkit*), becomes a `software` technology. A stop-list removes `Version`, `Score`, months and similar words.
4. **Statistical NER fallback.** `en_core_web_sm` entities labelled `PRODUCT`/`ORG`/… are accepted when all their tokens are CamelCase or alphanumeric (`StarCoder`).
5. Mentions inside double-quoted spans are ignored, because those are error messages.

### Versions

After each technology mention the linker skips bridge words (*version, library, server*) and accepts the next token if it looks like a version (`v?\d+(\.\d+)*`). Constraints come from the surrounding words:

| Text | Constraint |
|------|------------|
| `3.9 or later / higher / newer / +` | `>=3.9` |
| `11 or earlier / lower` | `<=11` |
| `at least 2.0` | `>=2.0` |
| `Python 3.8 through Python 3.12` | `>=3.8,<=3.12` |
| otherwise | `==x` |

Two more sources add versions: package pins in install commands (`pip install visionkit==1.5.0`) and release statements without a technology (`Version 2.4.0 added …`), which are attributed to the primary system.

### Errors

Errors contain paths, colons, quotes and dotted names, and tokenisers handle them badly, so they are matched on raw text by five rules:

1. quoted strings that start with an exception name, a log level (`WARN`, `W file.cc:`) or contain an error keyword;
2. unquoted `XError: message` statements, trimmed at an explanatory clause (*occurs, indicates, when …*) while keeping balanced parentheses;
3. bare exception classes, including dotted paths and `module.errors.X`/`module.exceptions.X`;
4. HTTP 4xx/5xx table rows;
5. known failure states (`CrashLoopBackOff`, `OOMKilled`).

Overlapping matches in the same segment are reduced to the longest one. Severity is `warning` for `*Warning`, `WARN` and deprecation messages, and `error` otherwise.

### Configuration

- **Environment variables**: `UPPER_SNAKE` names (at least one underscore). The value is taken only from `=`, because *reads X to override* is not an assignment.
- **Parameters**: `snake_case` names, dotted keys followed by `=` or *to* (`spark.executor.memory`), `set <key> to <value>`, `the parameter <key>`, and ML hyper-parameters (`learning rate of 2e-5`, `10 epochs`). Values come from `=`, `set … to …` and `defaults to`.
- **Commands**: code lines, plus inline commands that start with a known CLI tool and run until the first natural-language stop word (`python manage.py migrate` | *to initialise*). A tool followed by a number (`npm 10`) is a version mention, not a command.
- **Config files**: `.yaml/.toml/.ini/.env/...`, `requirements.txt`, `Dockerfile`.

URLs are blanked out before scanning so their path components are not read as parameters.

## 4. Relationship extraction

Relations are extracted per sentence from the spaCy dependency parse:

1. **Triggers**: tokens whose lemma is in a lexicon that maps it to a relation type and the prepositions it allows. Examples: `depend → REQUIRES {on}`, `build → USES {with, on, using}`, `write → WRITTEN_IN {in}`, `run → RUNS_ON {on}`, `compatible (ADJ) → COMPATIBLE_WITH {with}`.
2. **Objects**: technologies in the subtrees of `dobj/attr/acomp`, of `agent` and of allowed `prep → pobj`. Coordinated nouns are followed, but nested clauses (`relcl`, `acl`, `advcl`, …) are not, because their own triggers handle them. For a passive without an agent, the `nsubjpass` is the object (*PostgreSQL 14 is required*).
3. **Subject**:
   - the trigger's `nsubj`;
   - for a relative pronoun (*which requires*), the noun the clause modifies;
   - for `acl` on an attribute noun (*VisionKit is a toolkit written in C++*), the copula's subject;
   - inherited through `conj`, `xcomp` and `advcl`.

   A subject noun maps to a technology if it is one, or if it has a technology as `appos`, `compound` or `nmod`. Compounds are not used for "opaque" heads like *SDK*, *client* or *bindings* (*the Python SDK* is not Python). If no technology subject is found, the **primary system** is used: a discovered technology named in the title, or the first title word if it appears in the body.
4. **Type refinement**: `WRITTEN_IN` needs a language as the object, and `RUNS_ON` needs a platform. Otherwise the relation becomes `USES`. Negation (`neg` on the trigger, or on the copula for *is not compatible*) turns REQUIRES/USES/COMPATIBLE into `INCOMPATIBLE_WITH`.
5. **Noun-phrase rule**: `X with Y` / `X on Y` inside one phrase.
6. **Command filter**: tool mentions that are being invoked (`pip install`, `python manage.py`) are never relation arguments.

## 5. Structuring and output

The pipeline aggregates mentions into one record per technology (category, mention count, versions, sources, sections) and merges discovered names into longer forms (`DataFlow` → `DataFlow Server`). It also links errors and configuration items to an owning technology:

- dotted identifiers are resolved against the document's technologies (`org.apache.spark.SparkException` → Apache Spark);
- env-var and parameter prefixes are resolved the same way (`REDIS_PORT` → Redis);
- otherwise the first technology in the same sentence is used.

Output is one JSON record per document plus five corpus-wide CSV tables built with pandas.

## 6. Evaluation

See [`evaluation/README.md`](evaluation/README.md) for the protocol, the results and the error analysis.
