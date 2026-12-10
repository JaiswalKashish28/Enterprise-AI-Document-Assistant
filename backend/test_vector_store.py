import chromadb
import pytest

from app.services.vector_store import DocumentReplacementError, VectorStore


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


def _chunks(document_name, texts):
    return [
        {
            "chunk_id": index,
            "document_name": document_name,
            "page_number": 1,
            "text": text,
        }
        for index, text in enumerate(texts, start=1)
    ]


def _embeddings(chunks):
    return [[float(index), 1.0] for index, _ in enumerate(chunks)]


def test_replace_document_removes_stale_chunks_when_new_document_is_shorter(vector_store):
    name = "replacement.txt"
    vector_store.replace_document(
        _chunks(name, ["old chunk one", "old chunk two", "old chunk three"]),
        _embeddings(_chunks(name, ["old chunk one", "old chunk two", "old chunk three"])),
        owner_id=101,
    )

    vector_store.replace_document(
        _chunks(name, ["new shorter content"]),
        [[1.0, 0.0]],
        owner_id=101,
    )

    document = vector_store.get_document(name, owner_id=101)
    assert document["total_chunks"] == 1
    assert [chunk["text"] for chunk in document["chunks"]] == ["new shorter content"]


def test_replace_document_updates_all_chunks_when_document_size_is_unchanged(vector_store):
    name = "same_size.txt"
    vector_store.replace_document(
        _chunks(name, ["old first", "old second"]),
        _embeddings(_chunks(name, ["old first", "old second"])),
        owner_id=101,
    )

    vector_store.replace_document(
        _chunks(name, ["new first", "new second"]),
        [[0.0, 1.0], [1.0, 0.0]],
        owner_id=101,
    )

    document = vector_store.get_document(name, owner_id=101)
    assert document["total_chunks"] == 2
    assert {chunk["text"] for chunk in document["chunks"]} == {"new first", "new second"}


def test_replace_document_only_replaces_the_matching_users_document(vector_store):
    name = "shared_name.txt"
    owner_chunks = _chunks(name, ["owner one old", "owner one old extra"])
    other_owner_chunks = _chunks(name, ["owner two first", "owner two second"])
    vector_store.replace_document(owner_chunks, _embeddings(owner_chunks), owner_id=101)
    vector_store.replace_document(
        other_owner_chunks,
        _embeddings(other_owner_chunks),
        owner_id=202,
    )

    vector_store.replace_document(
        _chunks(name, ["owner one new"]),
        [[0.0, 1.0]],
        owner_id=101,
    )

    owner_document = vector_store.get_document(name, owner_id=101)
    other_owner_document = vector_store.get_document(name, owner_id=202)
    assert [chunk["text"] for chunk in owner_document["chunks"]] == ["owner one new"]
    assert {chunk["text"] for chunk in other_owner_document["chunks"]} == {
        "owner two first",
        "owner two second",
    }


def test_failed_vector_replacement_restores_previous_document(vector_store, monkeypatch):
    name = "failed_replacement.txt"
    original_chunks = _chunks(name, ["previous first", "previous second"])
    vector_store.replace_document(
        original_chunks,
        _embeddings(original_chunks),
        owner_id=101,
    )
    original_upsert = vector_store.collection.upsert
    calls = 0

    def fail_once(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("simulated ChromaDB failure")
        return original_upsert(**kwargs)

    monkeypatch.setattr(vector_store.collection, "upsert", fail_once)
    new_chunks = _chunks(name, ["replacement"])

    with pytest.raises(DocumentReplacementError, match="previous ChromaDB data was restored"):
        vector_store.replace_document(new_chunks, [[1.0, 0.0]], owner_id=101)

    document = vector_store.get_document(name, owner_id=101)
    assert {chunk["text"] for chunk in document["chunks"]} == {
        "previous first",
        "previous second",
    }


def test_failed_vector_replacement_reports_failed_rollback(vector_store, monkeypatch):
    name = "failed_rollback.txt"
    original_chunks = _chunks(name, ["previous content"])
    vector_store.replace_document(
        original_chunks,
        [[1.0, 0.0]],
        owner_id=101,
    )

    def fail_upsert(**_kwargs):
        raise RuntimeError("simulated persistent ChromaDB failure")

    monkeypatch.setattr(vector_store.collection, "upsert", fail_upsert)

    with pytest.raises(
        DocumentReplacementError,
        match="previous ChromaDB data could not be restored",
    ):
        vector_store.replace_document(
            _chunks(name, ["replacement"]),
            [[0.0, 1.0]],
            owner_id=101,
        )
