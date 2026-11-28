"""Build the multi-format sample corpus in data/samples/ from the plain-text sources in data/raw/.

Some documents are converted to PDF and DOCX so that every loader in the pipeline
is exercised by the sample set:

    install_guide_dataflow.txt     -> install_guide_dataflow.docx
    software_manual_visionkit.txt  -> software_manual_visionkit.docx
    research_paper_excerpt.txt     -> research_paper_excerpt.pdf
    incident_report_cluster.txt    -> incident_report_cluster.pdf
    *.md                           -> copied unchanged

Usage:
    python scripts/build_samples.py
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf as fitz
from docx import Document

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "samples"

TO_DOCX = {"install_guide_dataflow.txt", "software_manual_visionkit.txt"}
TO_PDF = {"research_paper_excerpt.txt", "incident_report_cluster.txt"}


def paragraphs(text: str) -> list[str]:
    return [p.strip("\n") for p in text.split("\n\n") if p.strip()]


def write_docx(text: str, dest: Path) -> None:
    doc = Document()
    paras = paragraphs(text)
    doc.add_heading(paras[0].strip(), level=0)
    for para in paras[1:]:
        stripped = para.strip()
        if para.startswith("    "):
            for line in para.splitlines():
                doc.add_paragraph(line.strip(), style="No Spacing")
        # Short lines without terminal punctuation are treated as section headings.
        elif len(stripped) < 60 and "\n" not in stripped and not stripped.endswith((".", ":")):
            doc.add_heading(stripped, level=1)
        else:
            doc.add_paragraph(stripped)
    doc.save(dest)


def write_pdf(text: str, dest: Path) -> None:
    pdf = fitz.open()
    page_rect = fitz.paper_rect("a4")
    margin = 56
    box = fitz.Rect(margin, margin, page_rect.width - margin, page_rect.height - margin)
    remaining = text
    while remaining:
        page = pdf.new_page(width=page_rect.width, height=page_rect.height)
        # insert_textbox returns a negative value when text does not fit; split by paragraphs.
        paras = paragraphs(remaining)
        chunk: list[str] = []
        for para in paras:
            trial = "\n\n".join(chunk + [para])
            probe = fitz.open()
            probe_page = probe.new_page(width=page_rect.width, height=page_rect.height)
            fits = probe_page.insert_textbox(box, trial, fontsize=10, fontname="helv") >= 0
            probe.close()
            if not fits and chunk:
                break
            chunk.append(para)
        page.insert_textbox(box, "\n\n".join(chunk), fontsize=10, fontname="helv")
        remaining = "\n\n".join(paras[len(chunk):])
    pdf.save(dest)
    pdf.close()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for src in sorted(RAW.iterdir()):
        if not src.is_file():
            continue
        text = src.read_text(encoding="utf-8")
        if src.name in TO_DOCX:
            dest = OUT / (src.stem + ".docx")
            write_docx(text, dest)
        elif src.name in TO_PDF:
            dest = OUT / (src.stem + ".pdf")
            write_pdf(text, dest)
        else:
            dest = OUT / src.name
            shutil.copyfile(src, dest)
        print(f"{src.name:35s} -> {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
