from pathlib import Path

from app.services.document_loader import load_document
from app.services.text_splitter import split_document


def test_split_loaded_pdf_document():
    file_path = Path(__file__).parent / "sample_documents" / "company_policy.pdf"
    pages = load_document(str(file_path))

    chunks = split_document(
        pages,
        document_name="company_policy.pdf",
        chunk_size=100,
        overlap=20,
    )

    assert chunks
    assert all(chunk["document_name"] == "company_policy.pdf" for chunk in chunks)
    assert all(chunk["text"] for chunk in chunks)
    assert chunks[0]["chunk_id"] == 1