import base64
import codecs
from io import BytesIO
import unicodedata
from pathlib import Path
from zipfile import ZipFile

import pypdfium2 as pdfium
from pypdf import PdfReader
from docx import Document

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
    """Extract paragraphs from a Word document."""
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

    text = "\n".join(paragraph.text for paragraph in document.paragraphs if paragraph.text.strip())
    return [{
        "page_number": None,
        "text": text,
    }]


def _validate_txt(file_path: str) -> None:
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    allowed_controls = {"\t", "\n", "\r", "\f"}
    try:
        with open(file_path, "rb") as source:
            while True:
                block = source.read(64 * 1024)
                if not block:
                    break
                text = decoder.decode(block)
                if any(
                    unicodedata.category(character) == "Cc" and character not in allowed_controls
                    for character in text
                ):
                    raise UnsupportedDocumentTypeError("File content is not plain text.")
            decoder.decode(b"", final=True)
    except UnicodeDecodeError as exc:
        raise DocumentValidationError("TXT files must contain valid UTF-8 text.") from exc


def extract_txt(file_path: str) -> list:
    """Extract UTF-8 text from a TXT file."""
    _validate_txt(file_path)
    with open(file_path, "r", encoding="utf-8-sig") as file:
        text = file.read()
    return [{
        "page_number": None,
        "text": text.strip(),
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
