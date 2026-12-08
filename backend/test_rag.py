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

from app.services.rag_service import RAGService, rerank_results


def test_rerank_results():
    results = [
        {"text": "General policy text", "distance": 0.2},
        {"text": "Employees receive 18 days of paid leave annually", "distance": 0.1},
    ]

    reranked = rerank_results("How many paid leave days", results)

    assert reranked[0]["text"].startswith("Employees")
    assert "rerank_score" in reranked[0]


def test_ask_document_returns_no_relevant_information(monkeypatch):
    rag = RAGService()
    monkeypatch.setattr(rag.embedding_service, "generate_query_embeddings", lambda question: [1.0, 0.0])

    def isolated_search(query_embedding, top_k=10, owner_id=None):
        assert owner_id == 101
        return []

    monkeypatch.setattr(rag.vector_store, "search", isolated_search)

    result = rag.ask_document("How many paid leaves", owner_id=101)

    assert result == {"answer": "No relevant information found.", "sources": []}