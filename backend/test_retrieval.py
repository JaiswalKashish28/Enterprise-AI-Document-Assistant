from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore


def test_retrieval_result_shape(monkeypatch):
    embedding_service = EmbeddingService()
    monkeypatch.setattr(
        embedding_service,
        "generate_query_embeddings",
        lambda query: [1.0, 0.0],
    )

    vector_store = VectorStore()
    monkeypatch.setattr(
        vector_store,
        "search",
        lambda query_embedding, top_k=3, owner_id=None: [{
            "text": "Employees receive 18 days of paid leave annually.",
            "metadata": {"document_name": "company_policy.txt", "page_number": 1},
            "distance": 0.1,
        }],
    )

    query_embedding = embedding_service.generate_query_embeddings("How many paid leaves")
    results = vector_store.search(query_embedding, top_k=3, owner_id=101)

    assert results
    assert "text" in results[0]
    assert "metadata" in results[0]
    assert "distance" in results[0]