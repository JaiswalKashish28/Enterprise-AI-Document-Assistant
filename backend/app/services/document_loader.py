import base64
import codecs
from io import BytesIO
import unicodedata
from pathlib import Path
from zipfile import ZipFile

import pypdfium2 as pdfium
from pypdf import PdfReader
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.azure_openai_service import AzureOpenAIService


class DocumentValidationError(ValueError):
    """Raised when an uploaded document is malformed or cannot be processed."""


class DocumentOCRError(RuntimeError):
    """Raised when an image-based PDF page cannot be rendered or transcribed."""


class UnsupportedDocumentTypeError(DocumentValidationError):
    """Raised when a file's contents do not match its supported extension."""


def _ocr_empty_pages(file_path: str, pages: list) -> None:
    """Use Azure OpenAI vision only for pages where pypdf found no text."""
    pages_to_process = [page for page in pages if not page["text"]]
    if not pages_to_process:
        return

    try:
        vision_service = AzureOpenAIService()
        with pdfium.PdfDocument(file_path) as document:
            for page_data in pages_to_process:
                page = document[page_data["page_number"] - 1]
                bitmap = None
                image = None
                rgb_image = None
                try:
                    bitmap = page.render(scale=2)
                    image = bitmap.to_pil()
                    rgb_image = image.convert("RGB")
                    with BytesIO() as output:
                        rgb_image.save(output, format="JPEG", quality=90, optimize=True)
                        image_data = base64.b64encode(output.getvalue()).decode("ascii")
                    page_data["text"] = vision_service.extract_text_from_image(
                        f"data:image/jpeg;base64,{image_data}"
                    ).strip()
                finally:
                    if rgb_image is not None:
                        rgb_image.close()
                    if image is not None:
                        image.close()
                    if bitmap is not None:
                        bitmap.close()
                    page.close()
    except Exception as exc:
        raise DocumentOCRError(
            "Azure OpenAI vision could not extract text from this PDF."
        ) from exc


def extract_pdf(file_path: str) -> list:
    """Extract text page by page from a PDF."""
    with open(file_path, "rb") as source:
        header = source.read(1024)
    if b"%PDF-" not in header:
        raise UnsupportedDocumentTypeError("File content does not match the .pdf extension.")

    try:
        reader = PdfReader(file_path, strict=True)
        if reader.is_encrypted:
            raise DocumentValidationError("Password-protected PDF files are not supported.")
        if not reader.pages:
            raise DocumentValidationError("PDF file contains no pages.")

        pages = [
            {
                "page_number": page_number,
                "text": (page.extract_text() or "").strip(),
            }
            for page_number, page in enumerate(reader.pages, start=1)
        ]
        if any(not page["text"] for page in pages):
            _ocr_empty_pages(file_path, pages)
        return pages
    except (DocumentValidationError, DocumentOCRError):
        raise
    except Exception as exc:
        raise DocumentValidationError("Malformed or unreadable PDF file.") from exc


def extract_docx(file_path: str) -> list:
    """Extract paragraphs and table rows from a Word document."""
    with open(file_path, "rb") as source:
        signature = source.read(4)
    if not signature.startswith(b"PK"):
        raise UnsupportedDocumentTypeError("File content does not match the .docx extension.")

    try:
        with ZipFile(file_path) as archive:
            members = set(archive.namelist())
        required_members = {"[Content_Types].xml", "word/document.xml"}
        if not required_members.issubset(members):
            raise UnsupportedDocumentTypeError("File is not a valid DOCX document.")

        document = Document(file_path)
    except DocumentValidationError:
        raise
    except Exception as exc:
        raise DocumentValidationError("Malformed or unreadable DOCX file.") from exc

    blocks = []
    table_references = []
    current_section = None
    paragraph_number = 0
    table_number = 0
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            paragraph_text = " ".join(block.text.split())
            if paragraph_text:
                if block.style and block.style.name.startswith("Heading"):
                    current_section = paragraph_text
                    reference = f"Section: {current_section}"
                else:
                    paragraph_number += 1
                    reference = f"Paragraph {paragraph_number}"
                    if current_section:
                        reference += f" (Section: {current_section})"
                blocks.append((paragraph_text, reference, None))
        elif isinstance(block, Table):
            table_number += 1
            for row_number, row in enumerate(block.rows, start=1):
                cells = [
                    " ".join(line.strip() for line in cell.text.splitlines() if line.strip())
                    for cell in row.cells
                ]
                if any(cells):
                    reference = f"Table {table_number}, row {row_number}"
                    if current_section:
                        reference += f" (Section: {current_section})"
                    blocks.append((
                        " | ".join(cells),
                        reference,
                        {"table_number": table_number, "row_number": row_number},
                    ))

    text = "\n".join(text for text, _, _ in blocks)
    return [{
        "page_number": None,
        "text": text,
        "citation_references": [reference for _, reference, _ in blocks],
        "table_references": [table_reference for _, _, table_reference in blocks],
    }]


def _decode_txt(content: bytes) -> str:
    if content.startswith(codecs.BOM_UTF8):
        encodings = ("utf-8-sig",)
    elif content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ("utf-16",)
    else:
        encodings = ("utf-8", "cp1252")

    text = None
    for encoding in encodings:
        try:
            text = content.decode(encoding, errors="strict")
            break
        except UnicodeDecodeError as exc:
            last_error = exc
    if text is None:
        raise DocumentValidationError(
            "TXT files must use UTF-8, UTF-16, or Windows-1252 encoding."
        ) from last_error

    allowed_controls = {"\t", "\n", "\r", "\f"}
    if any(
        unicodedata.category(character) == "Cc" and character not in allowed_controls
        for character in text
    ):
        raise UnsupportedDocumentTypeError("File content is not plain text.")
    return text


def extract_txt(file_path: str) -> list:
    """Extract supported plain-text encodings from a TXT file."""
    with open(file_path, "rb") as file:
        text = _decode_txt(file.read())
    return [{
        "page_number": None,
        "text": text,
        "citation_references": [
            f"Line {line_number}"
            for line_number, _ in enumerate(text.splitlines(), start=1)
        ],
    }]


def load_document(file_path: str) -> list:
    """Identify the file type and extract its content."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    extension = path.suffix.lower()
    if extension == ".pdf":
        pages = extract_pdf(file_path)
    elif extension == ".docx":
        pages = extract_docx(file_path)
    elif extension == ".txt":
        pages = extract_txt(file_path)
    else:
        raise UnsupportedDocumentTypeError(f"Unsupported file format: {extension}")

    if not any(page["text"] for page in pages):
        raise DocumentValidationError(
            "The document contains no extractable text."
        )

    return pages
