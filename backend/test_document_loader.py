from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
from docx import Document

from app.services import document_loader
from app.services.document_loader import (
    DocumentOCRError,
    DocumentValidationError,
    load_document,
)


SAMPLE_DOCUMENTS = Path(__file__).parent / "sample_documents"


@pytest.mark.parametrize("filename", [
    "company_policy.txt",
    "company_policy.pdf",
    "company_policy.docx",
])
def test_load_supported_document(filename):
    pages = load_document(str(SAMPLE_DOCUMENTS / filename))

    assert pages
    assert any(page["text"].strip() for page in pages)


def test_docx_extracts_paragraphs_and_multiple_tables_in_order(tmp_path):
    file_path = tmp_path / "ordered.docx"
    document = Document()
    document.add_paragraph("Introduction")
    first_table = document.add_table(rows=2, cols=2)
    first_table.cell(0, 0).text = "Name"
    first_table.cell(0, 1).text = "Role"
    first_table.cell(1, 0).text = "Avery"
    first_table.cell(1, 1).text = "Analyst"
    document.add_paragraph("Additional information")
    second_table = document.add_table(rows=1, cols=2)
    second_table.cell(0, 0).text = "Status"
    second_table.cell(0, 1).text = "Active"
    document.add_paragraph("Conclusion")
    document.save(file_path)

    pages = load_document(str(file_path))

    assert pages == [{
        "page_number": None,
        "text": (
            "Introduction\n"
            "Name | Role\n"
            "Avery | Analyst\n"
            "Additional information\n"
            "Status | Active\n"
            "Conclusion"
        ),
        "citation_references": [
            "Paragraph 1",
            "Table 1, row 1",
            "Table 1, row 2",
            "Paragraph 2",
            "Table 2, row 1",
            "Paragraph 3",
        ],
        "table_references": [
            None,
            {"table_number": 1, "row_number": 1},
            {"table_number": 1, "row_number": 2},
            None,
            {"table_number": 2, "row_number": 1},
            None,
        ],
    }]


def test_docx_preserves_empty_cells_between_values(tmp_path):
    file_path = tmp_path / "empty-cells.docx"
    document = Document()
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).text = "Left"
    table.cell(0, 2).text = "Right"
    table.cell(1, 1).text = "Middle"
    document.save(file_path)

    pages = load_document(str(file_path))

    assert pages[0]["text"] == "Left |  | Right\n | Middle | "
    assert pages[0]["page_number"] is None
    assert pages[0]["citation_references"] == ["Table 1, row 1", "Table 1, row 2"]
    assert pages[0]["table_references"] == [
        {"table_number": 1, "row_number": 1},
        {"table_number": 1, "row_number": 2},
    ]


def test_docx_without_tables_keeps_paragraph_extraction(tmp_path):
    file_path = tmp_path / "paragraphs.docx"
    document = Document()
    document.add_paragraph("First paragraph")
    document.add_paragraph("")
    document.add_paragraph("Second paragraph")
    document.save(file_path)

    pages = load_document(str(file_path))

    assert pages == [{
        "page_number": None,
        "text": "First paragraph\nSecond paragraph",
        "citation_references": ["Paragraph 1", "Paragraph 2"],
        "table_references": [None, None],
    }]


def test_docx_references_paragraphs_to_their_heading_section(tmp_path):
    file_path = tmp_path / "section.docx"
    document = Document()
    document.add_heading("Leave Policy", level=1)
    document.add_paragraph("Employees receive paid leave.")
    document.save(file_path)

    pages = load_document(str(file_path))

    assert pages[0]["citation_references"] == [
        "Section: Leave Policy",
        "Paragraph 1 (Section: Leave Policy)",
    ]
    assert pages[0]["table_references"] == [None, None]


@pytest.mark.parametrize(("encoding", "bom"), [
    ("utf-8", b""),
    ("utf-8", b"\xef\xbb\xbf"),
    ("utf-16-le", b"\xff\xfe"),
    ("utf-16-be", b"\xfe\xff"),
    ("cp1252", b""),
])
def test_txt_supports_common_encodings(tmp_path, encoding, bom):
    file_path = tmp_path / "encoded.txt"
    expected_text = "Caf\u00e9 \u2013 document text."
    file_path.write_bytes(bom + expected_text.encode(encoding))

    pages = load_document(str(file_path))

    assert pages == [{
        "page_number": None,
        "text": expected_text,
        "citation_references": ["Line 1"],
    }]
    assert pages[0]["citation_references"] == ["Line 1"]


def test_txt_preserves_original_line_numbers_for_blank_lines(tmp_path):
    file_path = tmp_path / "lines.txt"
    file_path.write_text("First line.\n\nThird line.", encoding="utf-8")

    pages = load_document(str(file_path))

    assert pages[0]["citation_references"] == ["Line 1", "Line 2", "Line 3"]


def test_txt_rejects_empty_file(tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_bytes(b"")

    with pytest.raises(DocumentValidationError, match="contains no extractable text"):
        load_document(str(file_path))


def test_txt_reports_undecodable_byte_sequence(tmp_path):
    file_path = tmp_path / "invalid.txt"
    file_path.write_bytes(b"valid text \x81 invalid byte")

    with pytest.raises(DocumentValidationError, match="Windows-1252 encoding"):
        load_document(str(file_path))


def _write_image_pdf(file_path: Path, page_count: int) -> None:
    image = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(image).text((8, 24), "Scanned text", fill="black")
    pixels = image.tobytes()
    image.close()

    writer = PdfWriter()
    for _ in range(page_count):
        page = writer.add_blank_page(width=240, height=80)
        image_object = DecodedStreamObject()
        image_object.set_data(pixels)
        image_object.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(240),
            NameObject("/Height"): NumberObject(80),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        })
        image_reference = writer._add_object(image_object)

        resources = DictionaryObject()
        resources[NameObject("/XObject")] = DictionaryObject({
            NameObject("/Im0"): image_reference,
        })
        page[NameObject("/Resources")] = resources

        content = DecodedStreamObject()
        content.set_data(b"q 240 0 0 80 0 0 cm /Im0 Do Q")
        page[NameObject("/Contents")] = writer._add_object(content)

    with file_path.open("wb") as output:
        writer.write(output)


def _mock_vision(monkeypatch, recognize):
    image_requests = []

    class FakeVisionService:
        def extract_text_from_image(self, image_data_url):
            image_requests.append(image_data_url)
            return recognize(image_data_url)

    monkeypatch.setattr(document_loader, "AzureOpenAIService", FakeVisionService)
    return image_requests


def test_text_pdf_does_not_invoke_ocr(monkeypatch):
    monkeypatch.setattr(
        document_loader,
        "AzureOpenAIService",
        lambda: pytest.fail("Vision extraction should not run when pypdf found text."),
    )

    pages = load_document(str(SAMPLE_DOCUMENTS / "company_policy.pdf"))

    assert any(page["text"] for page in pages)


def test_scanned_pdf_uses_ocr_and_preserves_page_number(tmp_path, monkeypatch):
    file_path = tmp_path / "scanned.pdf"
    _write_image_pdf(file_path, page_count=1)
    image_requests = _mock_vision(monkeypatch, lambda _image_data_url: "Scanned page text")

    pages = load_document(str(file_path))

    assert pages == [{"page_number": 1, "text": "Scanned page text"}]
    assert len(image_requests) == 1
    assert image_requests[0].startswith("data:image/jpeg;base64,")


def test_mixed_pdf_only_ocr_empty_pages_and_preserve_empty_results(tmp_path, monkeypatch):
    file_path = tmp_path / "mixed.pdf"
    _write_image_pdf(file_path, page_count=3)

    class FakePage:
        def __init__(self, text):
            self.text = text

        def extract_text(self):
            return self.text

    class FakeReader:
        is_encrypted = False
        pages = [FakePage("Native text"), FakePage(""), FakePage("")]

    monkeypatch.setattr(document_loader, "PdfReader", lambda *_args, **_kwargs: FakeReader())
    recognized_count = 0

    def recognize(_image_data_url):
        nonlocal recognized_count
        recognized_count += 1
        return "OCR text" if recognized_count == 1 else ""

    image_requests = _mock_vision(monkeypatch, recognize)

    pages = load_document(str(file_path))

    assert pages == [
        {"page_number": 1, "text": "Native text"},
        {"page_number": 2, "text": "OCR text"},
        {"page_number": 3, "text": ""},
    ]
    assert recognized_count == 2
    assert len(image_requests) == 2


def test_ocr_failure_raises_safe_processing_error(tmp_path, monkeypatch):
    file_path = tmp_path / "scanned.pdf"
    _write_image_pdf(file_path, page_count=1)

    def fail(_image_data_url):
        raise RuntimeError("machine-specific failure details")

    _mock_vision(monkeypatch, fail)

    with pytest.raises(DocumentOCRError) as error:
        load_document(str(file_path))

    assert "Azure OpenAI vision" in str(error.value)
    assert "machine-specific" not in str(error.value)
    assert isinstance(error.value.__cause__, RuntimeError)


def test_blank_scanned_pdf_returns_validation_error(tmp_path, monkeypatch):
    file_path = tmp_path / "blank.pdf"
    _write_image_pdf(file_path, page_count=1)
    _mock_vision(monkeypatch, lambda _image_data_url: "")

    with pytest.raises(DocumentValidationError, match="contains no extractable text"):
        load_document(str(file_path))

