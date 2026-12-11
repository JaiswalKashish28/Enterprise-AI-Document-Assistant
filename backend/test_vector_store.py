import chromadb
import pytest
from docx import Document

from app.services.document_loader import load_document
from app.services.text_splitter import split_document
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
            "chunk_index": 1,
            "document_id": 501,
            "user_id": 101,
            "document_name": "company_policy.txt",
            "filename": "company_policy.txt",
            "page_number": 1,
            "citation_reference": "Paragraph 2 (Section: Leave Policy)",
            "created_at": "2026-12-10T00:00:00+00:00",
            "text": "Employees receive 18 days of paid leave annually.",
        },
        {
            "chunk_id": 2,
            "chunk_index": 2,
            "document_id": 501,
            "user_id": 101,
            "document_name": "company_policy.txt",
            "filename": "company_policy.txt",
            "page_number": 1,
            "created_at": "2026-12-10T00:00:00+00:00",
            "text": "Leave requests must be submitted 3 working days in advance.",
        },
        {
            "chunk_id": 3,
            "chunk_index": 3,
            "document_id": 501,
            "user_id": 101,
            "document_name": "company_policy.txt",
            "filename": "company_policy.txt",
            "page_number": 1,
            "created_at": "2026-12-10T00:00:00+00:00",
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
    assert results[0]["metadata"]["document_id"] == 501
    assert results[0]["metadata"]["user_id"] == 101
    assert results[0]["metadata"]["filename"] == "company_policy.txt"
    assert results[0]["metadata"]["chunk_index"] == 1
    assert results[0]["metadata"]["page_number"] == 1
    assert results[0]["metadata"]["citation_reference"] == "Paragraph 2 (Section: Leave Policy)"
    assert results[0]["metadata"]["created_at"] == "2026-12-10T00:00:00+00:00"
    assert isinstance(results[0]["distance"], float)

    document = vector_store.get_document("company_policy.txt", owner_id=101)
    retrieved_chunk = next(chunk for chunk in document["chunks"] if chunk["chunk_index"] == 1)
    assert retrieved_chunk["document_id"] == 501
    assert retrieved_chunk["user_id"] == 101
    assert retrieved_chunk["filename"] == "company_policy.txt"
    assert retrieved_chunk["metadata"]["created_at"] == "2026-12-10T00:00:00+00:00"
    assert retrieved_chunk["citation_reference"] == "Paragraph 2 (Section: Leave Policy)"
    listed_document = vector_store.list_documents(owner_id=101)[0]
    assert listed_document["document_id"] == 501
    assert listed_document["user_id"] == 101
    assert listed_document["filename"] == "company_policy.txt"


def test_add_documents_fills_metadata_defaults_for_legacy_chunks(vector_store):
    chunk = {
        "chunk_id": 4,
        "document_name": "legacy.txt",
        "text": "Legacy chunk without optional metadata.",
    }

    vector_store.add_documents([chunk], [[1.0, 0.0]], owner_id=303)

    result = vector_store.search([1.0, 0.0], top_k=1, owner_id=303)[0]
    metadata = result["metadata"]
    assert metadata["user_id"] == 303
    assert metadata["filename"] == "legacy.txt"
    assert metadata["chunk_id"] == 4
    assert metadata["chunk_index"] == 4
    assert "document_id" not in metadata
    assert "page_number" not in metadata


def test_docx_table_row_citation_survives_chunking_and_chromadb_retrieval(
    vector_store,
    tmp_path,
):
    file_path = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Leave Policy", level=1)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Annual leave"
    table.cell(0, 1).text = "18 days"
    table.cell(1, 0).text = "Request notice"
    table.cell(1, 1).text = "3 working days"
    document.save(file_path)

    pages = load_document(str(file_path))
    chunks = split_document(
        pages,
        document_name="policy.docx",
        filename="policy.docx",
        chunk_size=1000,
        overlap=0,
    )
    row_chunks = [chunk for chunk in chunks if chunk.get("table_references")]
    assert [chunk["table_references"] for chunk in row_chunks] == [
        [{"table_number": 1, "row_number": 1}],
        [{"table_number": 1, "row_number": 2}],
    ]
    vector_store.add_documents(chunks, [[1.0, 0.0] for _ in chunks], owner_id=91899)

    results = vector_store.search([1.0, 0.0], top_k=len(chunks), owner_id=91899)

    stored_table_references = {
        result["metadata"]["table_references"]
        for result in results
        if result["metadata"].get("table_references")
    }
    assert stored_table_references == {
        '[{"table_number":1,"row_number":1}]',
        '[{"table_number":1,"row_number":2}]',
    }


def test_search_keeps_results_isolated_by_owner(vector_store):
    chunk = {
        "chunk_id": 1,
        "document_id": 91,
        "document_name": "same_name.txt",
        "text": "Shared filename but private content.",
    }
    vector_store.add_documents([chunk], [[1.0, 0.0]], owner_id=91801)
    vector_store.add_documents([chunk], [[1.0, 0.0]], owner_id=91802)

    owner_results = vector_store.search([1.0, 0.0], top_k=5, owner_id=91801)
    other_results = vector_store.search([1.0, 0.0], top_k=5, owner_id=91802)

    assert len(owner_results) == 1
    assert len(other_results) == 1
    assert owner_results[0]["metadata"]["user_id"] == 91801
    assert other_results[0]["metadata"]["user_id"] == 91802


def test_get_document_handles_legacy_metadata_missing_new_fields(vector_store):
    vector_store.collection.upsert(
        ids=["owner_404_old.txt_1"],
        embeddings=[[1.0, 0.0]],
        documents=["Legacy stored text."],
        metadatas=[{"owner_id": 404, "document_name": "old.txt", "chunk_id": 1}],
    )

    document = vector_store.get_document("old.txt", owner_id=404)

    assert document["document_id"] is None
    assert document["user_id"] == 404
    assert document["filename"] == "old.txt"
    assert document["chunks"][0]["chunk_index"] == 1
    assert document["chunks"][0]["page_number"] is None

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
    assert {chunk["user_id"] for chunk in owner_document["chunks"]} == {101}
    assert {chunk["user_id"] for chunk in other_owner_document["chunks"]} == {202}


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
