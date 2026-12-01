"""Bounded document extraction with stable PDF page and section references."""
import csv
import io
import re
import zipfile
from dataclasses import dataclass

import pymupdf
from docx import Document
from openpyxl import load_workbook

EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx"}
MAX_BYTES = 8 * 1024 * 1024
MAX_CHUNKS = 400
MAX_PAGES = 50
MAX_TEXT_CHARS = 500_000


@dataclass(frozen=True)
class Passage:
    text: str
    page: int | None = None
    section: str | None = None


def validate(extension: str, raw: bytes) -> None:
    if extension not in EXTENSIONS or not raw or len(raw) > MAX_BYTES:
        raise ValueError("Choose a supported file between 1 byte and 8 MB.")
    if extension == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("The file does not have a PDF header.")
    elif extension in {".docx", ".xlsx"}:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                required = "word/document.xml" if extension == ".docx" else "xl/workbook.xml"
                if len(entries) > 1000 or sum(item.file_size for item in entries) > 32 * 1024 * 1024:
                    raise ValueError("The Office document exceeds the expanded content limit.")
                if required not in archive.namelist():
                    raise ValueError("The Office document does not match its extension.")
        except zipfile.BadZipFile as error:
            raise ValueError("The Office file is invalid.") from error
    else:
        try:
            decoded = raw.decode("utf-8-sig")
            if "\0" in decoded:
                raise ValueError("Text files cannot contain null characters.")
        except UnicodeDecodeError as error:
            raise ValueError("Text files must use UTF-8 encoding.") from error


def pdf_passages(raw: bytes):
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if pdf.needs_pass or len(pdf) > MAX_PAGES:
            raise ValueError("Upload an unlocked PDF with at most 50 pages.")
        for page in pdf:
            if page.rect.width > 1800 or page.rect.height > 1800:
                raise ValueError("PDF page dimensions exceed the supported limit.")
            text = page.get_text(sort=True)
            if len(text.strip()) < 10:
                text_page = page.get_textpage_ocr(language="eng", dpi=110, full=True)
                text = page.get_text(textpage=text_page, sort=True)
            yield Passage(text, page.number + 1)


def word_passages(raw: bytes):
    doc = Document(io.BytesIO(raw))
    heading = None
    parts = []
    for paragraph in doc.paragraphs:
        if paragraph.style and paragraph.style.name.startswith("Heading"):
            if parts:
                yield Passage("\n".join(parts), section=heading)
            heading = paragraph.text[:240]
            parts = [paragraph.text]
        else:
            parts.append(paragraph.text)
    if parts:
        yield Passage("\n".join(parts), section=heading)
    for index, table in enumerate(doc.tables, 1):
        yield Passage("\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows),
                      section=f"Table {index}")


def sheet_passages(rows, section: str):
    batch = []
    header = ""
    for row_number, row in enumerate(rows, 1):
        if row_number > 5000 or len(row) > 100:
            raise ValueError("Tables are limited to 5,000 rows and 100 columns.")
        row_text = " | ".join("" if value is None else str(value) for value in row)
        if row_number == 1:
            header = row_text
        batch.append(f"Row {row_number}: {row_text}")
        if len(batch) == 15:
            yield Passage("\n".join([header, *batch]), section=section)
            batch = []
    if batch:
        yield Passage("\n".join([header, *batch]), section=section)


def extract(extension: str, raw: bytes):
    if extension == ".pdf":
        yield from pdf_passages(raw)
    elif extension == ".docx":
        yield from word_passages(raw)
    elif extension == ".xlsx":
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            if len(workbook.worksheets) > 20:
                raise ValueError("Workbooks are limited to 20 sheets.")
            for sheet in workbook.worksheets:
                if (sheet.max_row or 0) > 5000 or (sheet.max_column or 0) > 100:
                    raise ValueError("Tables are limited to 5,000 rows and 100 columns.")
                yield from sheet_passages(sheet.iter_rows(values_only=True), sheet.title)
        finally:
            workbook.close()
    else:
        text = raw.decode("utf-8-sig")
        if extension == ".csv":
            yield from sheet_passages(csv.reader(io.StringIO(text)), "CSV")
        elif extension == ".md":
            heading = None
            for part in re.split(r"(?m)(?=^#{1,6} +)", text):
                if part.strip():
                    if part.startswith("#"):
                        heading = part.splitlines()[0].lstrip("# ").strip()[:240]
                    yield Passage(part, section=heading)
        else:
            yield Passage(text)


def chunk(extension: str, raw: bytes, size: int = 150, overlap: int = 30) -> list[Passage]:
    if not 0 <= overlap < size:
        raise ValueError("Chunk overlap must be smaller than its size.")
    passages = []
    characters = 0
    for passage in extract(extension, raw):
        characters += len(passage.text)
        if characters > MAX_TEXT_CHARS:
            raise ValueError("Extracted text exceeds the processing limit.")
        words = re.findall(r"\S{1,120}", passage.text)
        for start in range(0, len(words), size - overlap):
            passages.append(Passage(" ".join(words[start:start + size]), passage.page, passage.section))
            if len(passages) > MAX_CHUNKS:
                raise ValueError("The file contains too many searchable passages.")
            if start + size >= len(words):
                break
    if not passages:
        raise ValueError("No searchable text was found.")
    return passages
