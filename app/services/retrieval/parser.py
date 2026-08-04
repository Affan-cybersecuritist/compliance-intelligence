import re
from pathlib import Path
import pdfplumber
import docx

from app.core.config import settings

def extract_text(file_path: str) -> str:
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
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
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
            tail = current[-overlap:]
            current = tail + "\n\n" + para

    if current:
        chunks.append(current)

    return chunks

def _split_oversized(text: str, max_chars: int, overlap: int) -> list[str]:
    lines = text.split("\n")
    pieces = []
    current = ""

    for line in lines:
        if len(line) > max_chars:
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
