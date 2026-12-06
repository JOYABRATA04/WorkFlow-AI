from io import BytesIO

import pymupdf
import pytest
from docx import Document

from app.rag.chunking import chunk_passages
from app.rag.parsing import MAX_FILE_SIZE, extract_passages
from app.services.errors import InvalidRequest


def test_pdf_keeps_page_numbers():
    with pymupdf.open() as pdf:
        for number in (1, 2):
            pdf.new_page().insert_text((72, 72), f"Policy text on page {number}.")
        passages = extract_passages("policy.pdf", pdf.tobytes())
    assert [(value.page_number, value.text.strip()) for value in passages] == [
        (1, "Policy text on page 1."), (2, "Policy text on page 2."),
    ]


def test_docx_keeps_headings_and_tables():
    doc = Document()
    doc.add_heading("Reimbursements", level=1)
    doc.add_paragraph("Submit an itemized receipt.")
    cells = doc.add_table(rows=1, cols=2).rows[0].cells
    cells[0].text = "Meals"
    cells[1].text = "800 per day"
    data = BytesIO()
    doc.save(data)
    passages = extract_passages("policy.docx", data.getvalue())
    assert len(passages) == 1
    assert passages[0].section == "Reimbursements"
    assert "Meals | 800 per day" in passages[0].text


def test_markdown_tracks_nested_headings_and_line_numbers():
    text = "# Leave\n\n## Carry-forward\n\n```\n# Example\n```\nCarry up to five earned days."
    [passage] = extract_passages("guide.markdown", text.encode())
    assert passage.section == "Leave / Carry-forward"
    assert passage.first_line == 4
    assert "Carry up to five" in passage.text


def test_plain_text_chunks_keep_overlap_and_line_range():
    [passage] = extract_passages("policy.txt", b"\xef\xbb\xbffirst second\r\nthird fourth fifth")
    def word_offsets(content, **kwargs):
        return {"offset_mapping": [(0, 5), (6, 12), (13, 18), (19, 25), (26, 31)]}

    first, second = chunk_passages([passage], word_offsets, size=3, overlap=1)
    assert (first.text, first.line_start, first.line_end) == ("first second\nthird", 1, 2)
    assert (second.text, second.line_start, second.line_end) == ("third fourth fifth", 2, 2)


@pytest.mark.parametrize(("filename", "content"), [
    ("policy.pdf", b"not a PDF"),
    ("policy.docx", b"not a DOCX"),
    ("policy.txt", b"\x00binary"),
    ("policy.txt", b"\xff\xff"),
    ("policy.md", b"\n\n"),
    ("policy.exe", b"print something"),
    ("policy.txt", b"z" * (MAX_FILE_SIZE + 1)),
])
def test_invalid_or_empty_files_are_rejected(filename, content):
    with pytest.raises(InvalidRequest):
        extract_passages(filename, content)
