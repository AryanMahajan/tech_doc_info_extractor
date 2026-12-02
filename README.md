# Automated Technical Document Information Extractor

An NLP pipeline that turns unstructured technical documents (software manuals, API references, research papers, installation guides, incident reports, READMEs) into structured, machine-readable **JSON** and **CSV**.

From each document it extracts:

| Type | Examples |
|------|----------|
| **Technologies** | languages, frameworks, libraries, databases, tools and platforms, each with a category (`Python` → language, `Django` → framework) |
| **Versions** | release numbers and compatibility constraints: `Python 3.9 or later` → `>=3.9`, `Python 3.8 through 3.12` → `>=3.8,<=3.12`, `pip install x==1.5.0` |
| **Dependencies** | typed relations: `REQUIRES`, `USES`, `WRITTEN_IN`, `RUNS_ON`, `COMPATIBLE_WITH`, `INCOMPATIBLE_WITH` |
| **Errors** | exceptions, error messages, warnings, HTTP status errors and failure states, with severity and the technology they belong to |
| **Configuration** | environment variables, parameters (snake_case, dotted keys, hyper-parameters), commands and config files, with their values |

Every extracted item keeps its **evidence sentence** and **section**, so results can be traced back to the source.

## Quick start

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm

python scripts/build_samples.py              # build the multi-format sample corpus
python -m tdie extract data/samples -o outputs
python -m tdie evaluate                      # precision / recall / F1 against gold labels
python -m pytest                             # 59 tests + 5 known-limitation xfails
```

`outputs/` will then contain:

```
outputs/
├── json/<document>.json      one structured record per document
├── csv/technologies.csv      corpus-wide tables (one row per item, with a document column)
├── csv/versions.csv
├── csv/dependencies.csv
├── csv/errors.csv
├── csv/configurations.csv
├── summary.json              corpus statistics
└── evaluation/               evaluation report (markdown, JSON, CSV)
```

Example output is in [`examples/`](examples/).

### Web UI

```bash
streamlit run app.py
```

Upload a document (TXT, MD, DOCX, PDF) or paste text. The page shows each extracted type in its own tab with the evidence sentence, and lets you download the CSV tables and JSON.

### Python API

```python
from tdie.pipeline import TechDocExtractor

extractor = TechDocExtractor()
result = extractor.extract("manual.pdf")           # .txt .md .docx .pdf
result = extractor.extract_text("Acme 1.2.0 depends on etcd 3.5 ...")

for dep in result["dependencies"]:
    print(dep["source"], dep["relation"], dep["target"], dep["target_constraint"])
# Acme REQUIRES etcd ==3.5
```

A guided walkthrough is in [`notebooks/demo.ipynb`](notebooks/demo.ipynb).

### CLI

```
python -m tdie extract <files or dirs...> [-o outputs] [-f json csv] [--print] [--model en_core_web_sm]
python -m tdie evaluate [--samples data/samples] [--gold data/annotations/gold.json] [-o outputs/evaluation]
```

## How it works

```
 ┌──────────┐   ┌──────────────┐   ┌──────────────────────────────┐   ┌────────────┐   ┌───────────┐
 │  Loader  │──▶│ Preprocessor │──▶│      spaCy analysis          │──▶│ Relations  │──▶│ Structure │
 │ TXT  MD  │   │ normalise    │   │ tokenizer tweaks             │   │ dependency │   │ JSON/CSV  │
 │ DOCX PDF │   │ sections     │   │ EntityRuler (gazetteer)      │   │ parse      │   │ linking   │
 │          │   │ NLTK Punkt   │   │ statistical NER (fallback)   │   │ triggers   │   │ summary   │
 └──────────┘   └──────────────┘   │ version linker               │   └────────────┘   └───────────┘
                                    │ error / config extractors    │
                                    └──────────────────────────────┘
```

1. **Loading** (`tdie/loader.py`). PyMuPDF and python-docx readers plus Markdown and plain-text parsers. They produce typed blocks (heading, text, code, list item, table row), and PDF line wraps and hyphenation are repaired.
2. **Preprocessing** (`tdie/preprocess.py`). Unicode and typography normalisation, section tracking, and NLTK Punkt sentence splitting. Dots inside `3.2.1`, `config.yaml` and `spark.driver.memory` are protected so they don't end a sentence.
3. **Entity recognition** (`tdie/nlp.py`, `tdie/entities.py`).
   - A 156-entry technology knowledge base (`tdie/resources/technologies.json`) is compiled into a spaCy **EntityRuler**. It runs before the statistical NER and handles case-sensitive names (`Go`, `Click`) and names that need context (`requests`).
   - Technologies missing from the knowledge base are found by **pattern rules** (a proper noun followed by a dotted version or by *framework*/*library*) and by spaCy **NER** `PRODUCT`/`ORG` predictions with software-like spelling.
   - A **version linker** attaches the following version number to each technology and reads constraint phrases (*or later*, *at least*, *through*).
4. **Errors and configuration** (`tdie/errors.py`, `tdie/config.py`). Regex extractors for text that tokenisers split badly: quoted diagnostics, `XError: message` statements, dotted exception classes, HTTP rows, log lines, `KEY=value`, `set key to value`, CLI commands and config files.
5. **Relation extraction** (`tdie/relations.py`). Uses the spaCy dependency parse:
   - Trigger verbs (*require, depend on, use, built with, written in, runs on, supports, compatible with*) are found first.
   - Subjects are resolved through relative clauses, conjunctions and passives. Objects are collected from object and prepositional subtrees.
   - Negation flips a relation to `INCOMPATIBLE_WITH`.
   - Statements with no technology as subject ("The dashboard is built with React") are attributed to the document's **primary system**, which is detected from the title.
6. **Structuring** (`tdie/pipeline.py`, `tdie/export.py`). Aggregates and de-duplicates the results, links errors and config items to their technology (`REDIS_PORT` → Redis, `org.apache.spark.SparkException` → Apache Spark), and writes JSON per document and CSV tables via pandas.

More detail is in [`docs/methodology.md`](docs/methodology.md).

## Evaluation

The project uses two annotated sets (see [`docs/evaluation/`](docs/evaluation/README.md)):

- **Development set**: 6 documents that the rules were developed on. These scores are an upper bound.
- **Held-out set**: 7 documents in two batches, written and annotated after development. Nothing was tuned on them.

| Type | Dev F1 | Held-out P | Held-out R | Held-out F1 |
|------|------:|------:|------:|------:|
| Technologies | 0.990 | 0.952 | 0.779 | 0.857 |
| Versions | 1.000 | 1.000 | 0.873 | 0.932 |
| Dependencies (labelled) | 0.879 | 0.500 | 0.204 | 0.290 |
| Errors | 1.000 | 1.000 | 0.833 | 0.909 |
| Configurations | 0.980 | 0.941 | 0.780 | 0.853 |
| **Macro-F1** | **0.970** | | | **0.768** |

On new documents, entity, version, error and configuration extraction stay accurate, with high precision. Relation extraction is the weak part: the fixed list of trigger verbs misses phrasings it has not seen. **[`results.md`](results.md)** has the full results: test suite, coverage, per-document scores, error analysis and performance.

## Project structure

```
tdie/                   the extractor package
  loader.py             TXT/MD/DOCX/PDF loaders
  preprocess.py         normalisation, sections, sentence splitting
  nlp.py                spaCy pipeline + knowledge base
  entities.py           technologies & versions
  errors.py             errors / exceptions / warnings
  config.py             env vars, parameters, commands, config files
  relations.py          dependency-parse relation extraction
  pipeline.py           end-to-end extractor
  export.py             JSON / CSV writers
  evaluate.py           precision / recall / F1 evaluation
  cli.py                command-line interface
  resources/technologies.json
data/
  raw/                  source texts of the development corpus
  samples/              multi-format corpus (TXT, MD, DOCX, PDF)
  heldout/              held-out test documents
  annotations/          gold labels (dev and held-out)
app.py                  Streamlit web UI
results.md              test, evaluation and performance results
docs/                   methodology and evaluation reports
examples/               sample outputs
notebooks/demo.ipynb    walkthrough
scripts/build_samples.py
tests/                  pytest suite
```

## Limitations

- The approach is rule-based with a statistical NER fallback, so it is precise but recall is limited to phrasings the rules cover (relations most of all).
- Technologies outside the knowledge base are found only when followed by a dotted version number or a word like *framework*.
- Scanned PDFs need OCR first. Only the text layer is read.
- English only.
