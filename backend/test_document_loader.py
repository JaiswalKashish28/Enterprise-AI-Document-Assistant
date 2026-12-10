from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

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

