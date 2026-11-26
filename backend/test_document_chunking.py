from app.services.document_loader import load_document
from app.services.text_splitter import split_document

file_path = "sample_documents/company_policy.pdf"

pages = load_document(file_path)
chunks = split_document(
    pages,
    document_name = "company_policy.pdf",
    chunk_size=100,
    overlap=20
)

for chunk in chunks:
    print("\n----------------------------")
    print("Chunk ID:", chunk["chunk_id"])
    print("Document:", chunk["document_name"])
    print("Page:", chunk["page_number"])
    print("Text:", chunk["text"])