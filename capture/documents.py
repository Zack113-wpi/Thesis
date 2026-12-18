"""Text from an uploaded or given document (U2, Q61): plain text, Markdown, PDF and Word.

Used by `capture ingest` and the workbench's Capture page, so both read a file the same way. Only the
text is kept: images, and the layout of tables and columns, are lost. A PDF that is only scanned images
has no text to give and is refused.

PDF needs `pypdf` and Word needs `python-docx` (both in the `ui` extra: `pip install -e ".[ui]"`).
"""

from __future__ import annotations

import io
from pathlib import Path

SUFFIXES = (".txt", ".md", ".pdf", ".docx")


class DocumentError(ValueError):
    """The file can't be read as text (unsupported type, missing library, no text, bad file)."""


def extract_text(name: str, data: bytes) -> str:
    """The text of a document, from its file name (for the type) and its bytes."""
    suffix = Path(name).suffix.lower()
    if suffix in (".txt", ".md"):
        text = _decode(name, data)
    elif suffix == ".pdf":
        text = _pdf_text(name, data)
    elif suffix == ".docx":
        text = _docx_text(name, data)
    else:
        raise DocumentError(f"{name}: can't read {suffix or 'a file with no extension'} files; use "
                            f"{', '.join(SUFFIXES)}")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise DocumentError(f"{name}: no text found" + (" (a scanned PDF has none to give)" if suffix == ".pdf" else ""))
    return text


def read_document(path: str | Path) -> str:
    p = Path(path)
    return extract_text(p.name, p.read_bytes())


def _decode(name: str, data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16 with a byte-order mark (e.g. PowerShell's >)
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise DocumentError(f"{name}: not UTF-8 text ({e.reason} at byte {e.start}); save it as UTF-8") from None


def _pdf_text(name: str, data: bytes) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:
        raise DocumentError(f"{name}: reading PDF needs pypdf; install it with: pip install -e \".[ui]\"") from None
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except PdfReadError as e:
        raise DocumentError(f"{name}: not a readable PDF ({e})") from None
    except Exception as e:  # noqa: BLE001 -- a damaged PDF can fail inside pypdf in many ways
        raise DocumentError(f"{name}: not a readable PDF ({type(e).__name__})") from None
    return "\n\n".join(p.strip() for p in pages if p.strip())


def _docx_text(name: str, data: bytes) -> str:
    try:
        import docx
    except ImportError:
        raise DocumentError(f"{name}: reading Word files needs python-docx; install it with: "
                            f"pip install -e \".[ui]\"") from None
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001 -- python-docx raises several kinds for a file that isn't a .docx
        raise DocumentError(f"{name}: not a readable Word (.docx) file ({type(e).__name__})") from None
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:  # table cells, row by row, after the paragraphs
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)
