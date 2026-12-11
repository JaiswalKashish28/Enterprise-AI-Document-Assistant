from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore
from app.services.azure_openai_service import AzureOpenAIService

embedding_service = EmbeddingService()
vector_store = VectorStore()
llm_service = AzureOpenAIService()

def ask_document(question: str):
    query_embedding = (
        embedding_service.generate_query_embeddings(question)
    )
    results = vector_store.search(query_embedding, top_k=3)

    if not results:
        return "No relevant information found."

    context_parts = []
    for result in results:
        metadata = result.get("metadata",{})
        source = metadata.get("document_name","Unknown")
        page = metadata.get("page_number","Unknown")

        context_parts.append(f"Source: {source}, Page: {page}\n" f"{result['text']}")
    
    context = "\n\n".join(context_parts)

    answer = llm_service.generate_answer(question=question, context=context)
    print("\n=========== RAG RESPONSE ==============")
    print("\nQuestion:", question)
    print("\nAnswer:", answer)
    print("\n============== RETRIEVED SOURCES ================")

    for result in results:
        print("Document:", result["metadata"].get("document_name"))
        print("Page:", result["metadata"].get("page_number"))
        print("Text:", result["text"])

    print("--------------------------------------------------------")

if __name__ == "__main__":
    question = "How many paid leaves can employees take?"
    ask_document(question)

import pytest

from app.services.rag_service import (
    RAGService,
    _filter_relevant_results,
    rerank_results,
)


def test_rerank_results():
    results = [
        {"text": "General policy text", "distance": 0.2},
        {"text": "Employees receive 18 days of paid leave annually", "distance": 0.1},
    ]

    reranked = rerank_results("How many paid leave days", results)

    assert reranked[0]["text"].startswith("Employees")
    assert "rerank_score" in reranked[0]


def test_relevant_query_prefers_semantically_and_lexically_relevant_chunks():
    results = [
        {
            "text": "The office is located downtown.",
            "metadata": {"document_name": "location.txt"},
            "distance": 0.45,
        },
        {
            "text": "Employees receive 18 paid leave days annually.",
            "metadata": {"document_name": "leave.txt"},
            "distance": 0.22,
        },
    ]

    ranked = rerank_results("How many paid leave days?", results)
    relevant = _filter_relevant_results(ranked)

    assert relevant[0]["metadata"]["document_name"] == "leave.txt"
    assert all(result["rerank_score"] >= 0.25 for result in relevant)


def test_similarity_threshold_rejects_weak_and_distant_matches():
    question = "alpha beta"
    results = rerank_results(question, [
        {"text": "weak semantic match", "distance": 0.66},
        {"text": "below the minimum score", "distance": 0.70},
        {"text": "alpha beta exact words", "distance": 0.86},
    ])

    relevant = _filter_relevant_results(results)

    assert [result["text"] for result in relevant] == ["weak semantic match"]


def test_relative_threshold_removes_results_far_below_best_match():
    question = "alpha beta"
    results = rerank_results(question, [
        {"text": "alpha beta best match", "distance": 0.1},
        {"text": "weak semantic match", "distance": 0.4},
    ])

    relevant = _filter_relevant_results(results)

    assert [result["text"] for result in relevant] == ["alpha beta best match"]


def test_ask_document_returns_no_relevant_information(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda question: [1.0, 0.0])

    def isolated_search(query_embedding, top_k=10, owner_id=None):
        assert owner_id == 101
        return []

    monkeypatch.setattr(rag.vector_store, "search", isolated_search)

    result = rag.ask_document("How many paid leaves", owner_id=101)

    assert result == {"answer": "No relevant information found.", "sources": []}


def test_irrelevant_query_returns_no_sources_and_skips_answer_generation(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])
    monkeypatch.setattr(
        rag.vector_store,
        "search",
        lambda *_args, **_kwargs: [
            {
                "text": "The cloud infrastructure uses distributed caches.",
                "metadata": {"document_name": "engineering.txt"},
                "distance": 0.94,
            },
            {
                "text": "The finance team reviews quarterly budgets.",
                "metadata": {"document_name": "finance.txt"},
                "distance": 0.72,
            },
        ],
    )
    monkeypatch.setattr(
        rag.llm_service,
        "generate_answer",
        lambda **_kwargs: pytest.fail("The LLM should not be called for irrelevant results."),
    )

    result = rag.ask_document("How many paid leave days?", owner_id=101)

    assert result == {"answer": "No relevant information found.", "sources": []}


def test_retrieval_uses_larger_owner_filtered_candidate_pool(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])
    search_args = {}

    def search(_query_embedding, top_k, owner_id):
        search_args.update(top_k=top_k, owner_id=owner_id)
        return []

    monkeypatch.setattr(rag.vector_store, "search", search)
    result = rag.ask_document("paid leave", owner_id=303)

    assert search_args == {"top_k": 20, "owner_id": 303}
    assert result["sources"] == []


def test_multi_document_retrieval_preserves_relevant_sources(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])
    retrieved = [
        {
            "text": "The policy provides 18 paid leave days.",
            "metadata": {"document_id": 1, "document_name": "policy-a.pdf", "page_number": 2},
            "distance": 0.1,
        },
        {
            "text": "The policy provides 18 paid leave days per year.",
            "metadata": {"document_id": 1, "document_name": "policy-a.pdf", "page_number": 3},
            "distance": 0.12,
        },
        {
            "text": "Paid leave is approved by the department manager.",
            "metadata": {"document_id": 2, "document_name": "policy-b.pdf", "page_number": 1},
            "distance": 0.2,
        },
    ]

    def search(_query_embedding, top_k, owner_id):
        assert top_k == 20
        assert owner_id == 404
        return retrieved

    monkeypatch.setattr(rag.vector_store, "search", search)
    monkeypatch.setattr(rag.llm_service, "generate_answer", lambda **_kwargs: "Answer")

    result = rag.ask_document("paid leave", owner_id=404)

    assert [source["document_name"] for source in result["sources"]] == [
        "policy-a.pdf",
        "policy-b.pdf",
        "policy-a.pdf",
    ]


def test_ask_document_preserves_chunk_metadata_in_source_citations(monkeypatch):
    rag = RAGService()
    metadata = {
        "document_id": 82,
        "user_id": 101,
        "owner_id": 101,
        "filename": "policy.pdf",
        "document_name": "policy.pdf",
        "page_number": 4,
        "citation_reference": "Line 12",
        "chunk_id": 7,
        "chunk_index": 7,
        "created_at": "2026-12-10T00:00:00+00:00",
    }
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])

    def search(_query_embedding, top_k=10, owner_id=None):
        assert owner_id == 101
        return [{
            "text": "Employees receive paid leave annually.",
            "metadata": metadata,
            "distance": 0.1,
        }]

    monkeypatch.setattr(rag.vector_store, "search", search)
    monkeypatch.setattr(rag.llm_service, "generate_answer", lambda **_kwargs: "Answer")

    result = rag.ask_document("How much paid leave?", owner_id=101)
    source = result["sources"][0]

    assert source["document_name"] == "policy.pdf"
    assert source["filename"] == "policy.pdf"
    assert source["document_id"] == 82
    assert source["user_id"] == 101
    assert source["chunk_index"] == 7
    assert source["page_number"] == 4
    assert source["citation_reference"] == "Line 12"
    assert source["metadata"] == metadata


def test_ask_document_handles_legacy_citation_metadata(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])
    monkeypatch.setattr(
        rag.vector_store,
        "search",
        lambda *_args, **_kwargs: [{
            "text": "Legacy document text.",
            "metadata": {
                "owner_id": 202,
                "document_name": "legacy.txt",
                "chunk_id": 3,
            },
            "distance": 0.1,
        }],
    )
    monkeypatch.setattr(rag.llm_service, "generate_answer", lambda **_kwargs: "Answer")

    source = rag.ask_document("legacy document", owner_id=202)["sources"][0]

    assert source["document_name"] == "legacy.txt"
    assert source["filename"] == "legacy.txt"
    assert source["document_id"] is None
    assert source["user_id"] == 202
    assert source["chunk_index"] == 3
    assert source["page_number"] is None
    assert source["citation_reference"] is None


def test_ask_document_preserves_non_pdf_citation_reference_without_page_number(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda _question: [1.0, 0.0])
    monkeypatch.setattr(
        rag.vector_store,
        "search",
        lambda *_args, **_kwargs: [{
            "text": "Leave policy section text.",
            "metadata": {
                "document_name": "policy.docx",
                "filename": "policy.docx",
                "citation_reference": "Table 2, row 3 (Section: Leave Policy)",
            },
            "distance": 0.1,
        }],
    )
    contexts = []
    monkeypatch.setattr(
        rag.llm_service,
        "generate_answer",
        lambda **kwargs: contexts.append(kwargs["context"]) or "Answer",
    )

    source = rag.ask_document("Leave rules", owner_id=202)["sources"][0]

    assert source["page_number"] is None
    assert source["citation_reference"] == "Table 2, row 3 (Section: Leave Policy)"
    assert source["table_references"] == [{"table_number": 2, "row_number": 3}]
    assert "Page: None" not in contexts[0]
    assert "Table 2, row 3 (Section: Leave Policy)" in contexts[0]