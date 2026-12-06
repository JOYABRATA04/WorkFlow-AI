import re
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
from threading import Lock
from zipfile import BadZipFile, ZipFile

import pymupdf
from docx import Document
from docx.opc.exceptions import OpcError
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.errors import InvalidRequest

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_TEXT_CHARS = 500_000
MAX_PDF_PAGES = 200
MAX_DOCX_UNCOMPRESSED = 25 * 1024 * 1024
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}
pdf_lock = Lock()
MARKDOWN_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*(?:\s+#+)?$")
MARKDOWN_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class Passage:
    text: str
    page_number: int | None = None
    section: str | None = None
    first_line: int | None = None


def upload_filename(value: str | None) -> str:
    name = PurePosixPath((value or "").replace("\\", "/")).name.strip()
    if not name or len(name) > 180 or not name.isprintable():
        raise InvalidRequest("Use a printable filename of at most 180 characters.")
    if PurePosixPath(name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise InvalidRequest("Upload a PDF, DOCX, TXT, or Markdown file.")
    return name


def pdf_passages(content: bytes) -> list[Passage]:
    if b"%PDF-" not in content[:1024]:
        raise InvalidRequest("The file does not have a PDF header.")
    with pdf_lock, pymupdf.open(stream=content, filetype="pdf") as pdf:
        if pdf.needs_pass:
            raise InvalidRequest("Upload an unencrypted PDF.")
        if pdf.page_count > MAX_PDF_PAGES:
            raise InvalidRequest(f"PDFs can contain up to {MAX_PDF_PAGES} pages.")
        return nonempty_passages(
            Passage(page.get_text(sort=True), page_number=number)
            for number, page in enumerate(pdf, start=1)
        )


def docx_passages(content: bytes) -> list[Passage]:
    with ZipFile(BytesIO(content)) as archive:
        names = archive.namelist()
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            raise InvalidRequest("The file is not a Word document.")
        if sum(entry.file_size for entry in archive.infolist()) > MAX_DOCX_UNCOMPRESSED:
            raise InvalidRequest("The expanded DOCX exceeds the size limit.")

    document = Document(BytesIO(content))
    passages = []
    section = "Document body"
    paragraphs = []
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            style = block.style.name if block.style else ""
            if block.text.strip() and (style == "Title" or re.fullmatch(r"Heading [1-9]", style)):
                passages.append(Passage("\n\n".join(paragraphs), section=section))
                section = block.text.strip()[:255]
                paragraphs = []
            else:
                paragraphs.append(block.text)
        elif isinstance(block, Table):
            paragraphs.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
    passages.append(Passage("\n\n".join(paragraphs), section=section))
    return passages


def markdown_passages(text: str) -> list[Passage]:
    passages = []
    lines = []
    sections: list[tuple[int, str]] = []
    first_line = 1
    fence = ""
    for number, line in enumerate(text.split("\n"), start=1):
        marker = MARKDOWN_FENCE.match(line)
        if marker:
            token, suffix = marker.groups()
            if not fence:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not suffix.strip():
                fence = ""
            lines.append(line)
            continue
        heading = MARKDOWN_HEADING.match(line) if not fence else None
        if heading:
            section = " / ".join(title for _, title in sections) or "Document body"
            passages.append(Passage("\n".join(lines), section=section[:255], first_line=first_line))
            level = len(heading[1])
            sections = [(depth, title) for depth, title in sections if depth < level]
            sections.append((level, heading[2].strip()))
            lines = []
            first_line = number + 1
        else:
            lines.append(line)
    section = " / ".join(title for _, title in sections) or "Document body"
    passages.append(Passage("\n".join(lines), section=section[:255], first_line=first_line))
    return passages


def nonempty_passages(passages: Iterable[Passage]) -> list[Passage]:
    result = []
    chars = 0
    for passage in passages:
        chars += len(passage.text)
        if chars > MAX_TEXT_CHARS:
            raise InvalidRequest("The extracted text exceeds the size limit.")
        if any(character.isalnum() for character in passage.text):
            result.append(passage)
    return result


def extract_passages(filename: str, content: bytes) -> list[Passage]:
    if not content or len(content) > MAX_FILE_SIZE:
        raise InvalidRequest("Upload a nonempty file no larger than 5 MiB.")
    extension = PurePosixPath(upload_filename(filename)).suffix.lower()
    try:
        if extension == ".pdf":
            passages = pdf_passages(content)
        elif extension == ".docx":
            passages = nonempty_passages(docx_passages(content))
        else:
            text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
            if "\0" in text:
                raise InvalidRequest("Text and Markdown uploads must contain UTF-8 text.")
            if len(text) > MAX_TEXT_CHARS:
                raise InvalidRequest("The extracted text exceeds the size limit.")
            sections = markdown_passages(text) if extension != ".txt" else [Passage(text, first_line=1)]
            passages = nonempty_passages(sections)
    except InvalidRequest:
        raise
    except (BadZipFile, OpcError, SyntaxError, RuntimeError, ValueError, OSError, KeyError) as error:
        raise InvalidRequest("The file is unreadable or does not match its extension.") from error
    if not passages:
        raise InvalidRequest("No searchable text was found. Scanned PDFs require a text layer.")
    return passages
