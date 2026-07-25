"""
Handles reading uploaded policy documents (PDF, DOCX, or plain text)
and turning them into clean text, then splitting into chunks that
can be matched against ISO 27001 / DPDP controls.
"""

import re
from pathlib import Path

import pdfplumber
import docx


def extract_text(file_path: str) -> str:
    """Reads a PDF, DOCX, or TXT file and returns its raw text."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _extract_pdf(file_path)
    elif suffix == ".docx":
        return _extract_docx(file_path)
    elif suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore")
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def _extract_pdf(file_path: str) -> str:
    text_parts = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _extract_docx(file_path: str) -> str:
    document = docx.Document(file_path)
    return "\n".join(p.text for p in document.paragraphs if p.text.strip())


def chunk_text(text: str, max_chars: int = 1200, min_chars: int = 400, overlap: int = 150) -> list[str]:
    """
    Splits text into chunks along paragraph/section boundaries. Paragraphs
    are only merged together while the running chunk is still small
    (< min_chars); once a chunk reaches a reasonable size on its own, it's
    closed off rather than greedily topped up with the next paragraph.
    Without this, a short section (e.g. one policy topic) can end up
    blended into the same chunk as the next, unrelated section just
    because both were short enough to fit under max_chars — which confuses
    retrieval into treating the blended chunk as "about" whichever topic
    the model happens to pick a sentence from. Overlap keeps context from
    being cut off between chunks that do get split.
    """
    # Normalize whitespace
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    # Split into paragraphs first
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # A "paragraph" longer than max_chars either really is one long
            # paragraph, or — very commonly for PDF-extracted text, which
            # pdfplumber joins with single newlines rather than blank lines
            # — blank-line splitting above found no paragraph breaks at all,
            # so the *entire document* landed here as one giant blob. Either
            # way, dumping it as a single unsplit chunk defeats retrieval
            # entirely (every control query compares against the whole
            # document at once instead of a focused excerpt), so split it
            # further instead of letting it stand alone.
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_split_oversized(para, max_chars, overlap))
        elif not current:
            current = para
        elif len(current) < min_chars and len(current) + len(para) <= max_chars:
            current += "\n\n" + para
        else:
            chunks.append(current)
            # start new chunk, carrying a bit of overlap from the end of the last one
            tail = current[-overlap:]
            current = tail + "\n\n" + para

    if current:
        chunks.append(current)

    return chunks


def _split_oversized(text: str, max_chars: int, overlap: int) -> list[str]:
    """Splits a block of text that has no usable blank-line paragraph breaks
    into max_chars-sized pieces, preferring to break on line boundaries
    (PDF text is line-delimited, not paragraph-delimited) with overlap so
    context isn't lost at the seams."""
    lines = text.split("\n")
    pieces = []
    current = ""

    for line in lines:
        if len(line) > max_chars:
            # a single line longer than max_chars: hard-split it by character count
            if current:
                pieces.append(current)
                current = ""
            step = max_chars - overlap
            for i in range(0, len(line), step):
                pieces.append(line[i:i + max_chars])
        elif not current:
            current = line
        elif len(current) + len(line) + 1 <= max_chars:
            current += "\n" + line
        else:
            pieces.append(current)
            tail = current[-overlap:]
            current = tail + "\n" + line

    if current:
        pieces.append(current)

    return pieces
