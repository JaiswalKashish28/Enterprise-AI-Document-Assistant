from pathlib import Path

import pytest

from app.services.document_loader import load_document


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

