# Automated Technical Document Information Extractor

An NLP pipeline that turns unstructured technical documents (manuals, API docs, research papers, install guides, system reports) into structured, machine-readable JSON and CSV.

It extracts:

- **Technologies**: programming languages, frameworks, libraries, tools, platforms
- **Versions**: release numbers and compatibility constraints
- **Dependencies**: relations between packages, libraries and frameworks
- **Errors**: exceptions, error messages, warnings, diagnostics
- **Configuration**: parameters, environment variables, commands and their values

> Work in progress. See the phase-by-phase commit history.

## Setup

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python scripts/build_samples.py
```
