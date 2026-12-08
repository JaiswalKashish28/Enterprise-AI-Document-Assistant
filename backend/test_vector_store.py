import chromadb
import pytest

from app.services.vector_store import VectorStore


@pytest.fixture
def vector_store(monkeypatch):
    monkeypatch.setattr(
        "app.services.vector_store.chromadb.PersistentClient",
        lambda path: chromadb.EphemeralClient(),
    )
    return VectorStore()


def test_add_documents_and_search(vector_store):
    chunks = [
        {
            "chunk_id": 1,
            "document_name": "company_policy.txt",
            "page_number": 1,
            "text": "Employees receive 18 days of paid leave annually.",
        },
        {
            "chunk_id": 2,
            "document_name": "company_policy.txt",
            "page_number": 1,
            "text": "Leave requests must be submitted 3 working days in advance.",
        },
        {
            "chunk_id": 3,
            "document_name": "company_policy.txt",
            "page_number": 1,
            "text": "Emergency leave requires manager approval.",
        },
    ]
    embeddings = [
        [1.0, 0.0],
        [0.8, 0.6],
        [0.0, 1.0],
    ]

    count = vector_store.add_documents(chunks, embeddings, owner_id=101)

    assert count == 3
    results = vector_store.search([1.0, 0.0], top_k=3, owner_id=101)

    assert len(results) == 3
    assert results[0]["text"] == chunks[0]["text"]
    assert results[0]["metadata"]["document_name"] == "company_policy.txt"
    assert isinstance(results[0]["distance"], float)


def test_delete_document(vector_store):
    chunks = [{
        "chunk_id": 1,
        "document_name": "delete_me.txt",
        "page_number": None,
        "text": "Temporary document content.",
    }]

    vector_store.add_documents(chunks, [[1.0, 0.0]], owner_id=101)

    assert vector_store.delete_document("delete_me.txt", owner_id=202) == 0
    assert vector_store.delete_document("delete_me.txt", owner_id=101) == 1