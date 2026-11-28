"""Document loaders: read TXT, Markdown, DOCX and PDF files into a list of raw blocks.

Every loader returns a :class:`RawDocument` whose ``blocks`` are tagged with a coarse
``kind`` so the preprocessor can treat headings, code, list items and table rows
differently from running prose.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SUPPORTED_EXTENSIONS = {".txt", ".md", ".markdown", ".docx", ".pdf"}

# Block kinds
HEADING = "heading"
TEXT = "text"
CODE = "code"
LIST_ITEM = "list_item"
TABLE_ROW = "table_row"


@dataclass
class Block:
    text: str
    kind: str = TEXT


@dataclass
class RawDocument:
    doc_id: str
    source: str
    fmt: str
    blocks: list[Block] = field(default_factory=list)


class UnsupportedFormatError(ValueError):
    pass


# --------------------------------------------------------------------------- helpers
_NUMBERED_HEADING = re.compile(r"^\d+(\.\d+)*\.?\s+[A-Z][\w /&-]{0,60}$")


def _looks_like_heading(line: str) -> bool:
    """Heuristic heading detector for plain-text documents."""
    line = line.strip()
    if not line or len(line) > 80:
        return False
    if _NUMBERED_HEADING.match(line):
        return True
    if line.endswith((".", ",", ";", ":", '"')):
        return False
    words = line.split()
    if len(words) > 8:
        return False
    # Title Case or single capitalised words such as "Abstract", "Root Cause".
    capitalised = sum(1 for w in words if w[:1].isupper() or not w[:1].isalpha())
    return capitalised / len(words) >= 0.6 and not re.search(r"[=\"']", line)


def _split_paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


# --------------------------------------------------------------------------- loaders
def _load_plain(text: str) -> list[Block]:
    blocks: list[Block] = []
    for para in _split_paragraphs(text):
        lines = para.splitlines()
        if all(l.startswith(("    ", "\t")) for l in lines if l.strip()):
            blocks.extend(Block(l.strip(), CODE) for l in lines if l.strip())
        elif len(lines) == 1 and _looks_like_heading(lines[0]):
            blocks.append(Block(lines[0].strip(), HEADING))
        else:
            blocks.append(Block(" ".join(l.strip() for l in lines), TEXT))
    return blocks


_MD_TABLE_SEP = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")
_MD_LIST = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _load_markdown(text: str) -> list[Block]:
    blocks: list[Block] = []
    in_fence = False
    prose: list[str] = []

    def flush() -> None:
        if prose:
            blocks.append(Block(" ".join(prose), TEXT))
            prose.clear()

    for raw in text.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            flush()
            in_fence = not in_fence
            continue
        if in_fence:
            if line.strip():
                blocks.append(Block(line.strip(), CODE))
            continue
        if not line.strip():
            flush()
            continue
        if line.startswith("#"):
            flush()
            blocks.append(Block(line.lstrip("#").strip(), HEADING))
        elif line.lstrip().startswith("|"):
            flush()
            if _MD_TABLE_SEP.match(line.strip()):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            blocks.append(Block(" | ".join(c for c in cells if c), TABLE_ROW))
        elif _MD_LIST.match(line):
            flush()
            blocks.append(Block(_MD_LIST.sub("", line).strip(), LIST_ITEM))
        elif line.startswith(("    ", "\t")) and not prose:
            blocks.append(Block(line.strip(), CODE))
        else:
            prose.append(line.strip())
    flush()
    return blocks


def _load_docx(path: Path) -> list[Block]:
    from docx import Document  # python-docx

    document = Document(str(path))
    blocks: list[Block] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if style.startswith(("heading", "title")):
            blocks.append(Block(text, HEADING))
        elif style in {"no spacing", "code", "html preformatted"}:
            blocks.append(Block(text, CODE))
        elif style.startswith("list"):
            blocks.append(Block(text, LIST_ITEM))
        else:
            blocks.append(Block(text, TEXT))
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                blocks.append(Block(" | ".join(cells), TABLE_ROW))
    return blocks


def _load_pdf(path: Path) -> list[Block]:
    import pymupdf

    blocks: list[Block] = []
    with pymupdf.open(str(path)) as pdf:
        for page in pdf:
            # Each PDF text block roughly corresponds to one paragraph.
            for *_, text, _block_no, block_type in page.get_text("blocks", sort=True):
                if block_type != 0:  # 1 == image block
                    continue
                for para in _split_paragraphs(text):
                    lines = [l.strip() for l in para.splitlines() if l.strip()]
                    if not lines:
                        continue
                    if len(lines) == 1 and _looks_like_heading(lines[0]):
                        blocks.append(Block(lines[0], HEADING))
                    else:
                        blocks.append(Block(_join_wrapped(lines), TEXT))
    return blocks


def _join_wrapped(lines: list[str]) -> str:
    """Join visually wrapped PDF lines, repairing words hyphenated across a line break."""
    out = lines[0]
    for line in lines[1:]:
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line
        else:
            out = f"{out} {line}"
    return out


# --------------------------------------------------------------------------- public API
def load_document(path: str | Path) -> RawDocument:
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(f"Unsupported file type: {path.name}")

    if ext == ".txt":
        blocks = _load_plain(path.read_text(encoding="utf-8", errors="replace"))
    elif ext in {".md", ".markdown"}:
        blocks = _load_markdown(path.read_text(encoding="utf-8", errors="replace"))
    elif ext == ".docx":
        blocks = _load_docx(path)
    else:
        blocks = _load_pdf(path)

    return RawDocument(doc_id=path.stem, source=str(path), fmt=ext.lstrip("."), blocks=blocks)


def iter_documents(directory: str | Path) -> list[RawDocument]:
    directory = Path(directory)
    files = sorted(p for p in directory.iterdir() if p.suffix.lower() in SUPPORTED_EXTENSIONS)
    return [load_document(p) for p in files]
