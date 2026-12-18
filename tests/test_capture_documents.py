"""U2 (Q61): text from .txt, .md, .pdf and .docx files, for `capture ingest` and the workbench."""

from __future__ import annotations

import io

import pytest

from capture.documents import DocumentError, extract_text, read_document


def make_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with these lines of text (Helvetica), built by hand so the test needs no writer."""
    content = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({line}) Tj 0 -16 Td" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
         "/Resources << /Font << /F1 5 0 R >> >> >>"),
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    if table:
        t = document.add_table(rows=len(table), cols=len(table[0]))
        for i, row in enumerate(table):
            for j, cell in enumerate(row):
                t.cell(i, j).text = cell
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("name", ["notes.txt", "notes.md", "NOTES.TXT"])
def test_plain_text_and_markdown_are_read_as_utf8(name):
    text = "Pump P-101 tripped at 06:40.\r\nFlow 41 m³/h, rated 120 m³/h.\r\n"
    assert extract_text(name, text.encode("utf-8")) == "Pump P-101 tripped at 06:40.\nFlow 41 m³/h, rated 120 m³/h."


def test_a_byte_order_mark_is_dropped():
    assert extract_text("a.txt", "\ufeffBearing at 42 °C".encode()) == "Bearing at 42 °C"
    assert extract_text("a.txt", "Bearing at 42 °C".encode("utf-16")) == "Bearing at 42 °C"  # PowerShell's >


def test_text_that_is_not_utf8_is_refused_with_a_reason():
    with pytest.raises(DocumentError, match=r"a\.txt: not UTF-8 text .*save it as UTF-8"):
        extract_text("a.txt", "Lager 42 °C".encode("cp1252"))


def test_a_pdf_gives_its_text():
    pytest.importorskip("pypdf")
    text = extract_text("report.pdf", make_pdf(["Vibration alarm on P-101.", "Alignment within spec."]))
    assert "Vibration alarm on P-101." in text and "Alignment within spec." in text


def test_a_pdf_without_text_is_refused():
    pytest.importorskip("pypdf")
    with pytest.raises(DocumentError, match=r"scan\.pdf: no text found \(a scanned PDF has none to give\)"):
        extract_text("scan.pdf", make_pdf([]))


def test_a_broken_pdf_is_refused():
    pytest.importorskip("pypdf")
    with pytest.raises(DocumentError, match=r"bad\.pdf: not a readable PDF"):
        extract_text("bad.pdf", b"%PDF-1.4\nthis is not a pdf")


def test_a_word_file_gives_its_paragraphs_then_its_tables():
    data = make_docx(["Interview with the shift lead.", "", "We opened the valve."],
                     table=[["Time", "Flow"], ["06:40", "41 m³/h"]])
    assert extract_text("interview.docx", data) == (
        "Interview with the shift lead.\n\nWe opened the valve.\nTime | Flow\n06:40 | 41 m³/h")


def test_a_file_that_is_not_word_is_refused():
    pytest.importorskip("docx")
    with pytest.raises(DocumentError, match=r"x\.docx: not a readable Word \(\.docx\) file"):
        extract_text("x.docx", b"plain text, not a zip")


@pytest.mark.parametrize("name", ["old.doc", "sheet.xlsx", "README"])
def test_other_types_are_refused_with_the_list_of_types(name):
    with pytest.raises(DocumentError, match=r"use \.txt, \.md, \.pdf, \.docx"):
        extract_text(name, b"anything")


def test_an_empty_file_is_refused():
    with pytest.raises(DocumentError, match="no text found"):
        extract_text("empty.md", b"  \n\n ")


def test_read_document_reads_a_path(tmp_path):
    p = tmp_path / "brief.md"
    p.write_bytes(b"# Brief\n\nLow flow on P-101.\n")
    assert read_document(p) == "# Brief\n\nLow flow on P-101."
