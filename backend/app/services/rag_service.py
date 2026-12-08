from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore
from app.services.azure_openai_service import AzureOpenAIService


def rerank_results(question: str, results: list) -> list:
    import re
    question_words = set(re.findall(r"\b[a-zA-Z0-9]+\b",question.lower()))
    stop_words = {
        "what", "is", "are", "the", "a", "an", "of", "and", "or", "for", "to", "in", "on", "how", "many",
        "much", "does", "do", "can", "per", "with", "be", "allowed", "it"
    }

    question_words -= stop_words
    for item in results:
        chunk_text = item.get("text", "").lower()
        chunk_words = set(re.findall(r"\b[a-zA-Z0-9]+\b", chunk_text))
        if question_words:
            keyword_score = (len(question_words & chunk_words) / len(question_words))
        else:
            keyword_score = 0
        distance = item.get("distance", 1.0)
        semantic_score = max(0, min(1, 1 - distance))
        item["rerank_score"] = (
            0.65 * semantic_score + 0.35 * keyword_score
        )
    return sorted(results, key=lambda item: item["rerank_score"], reverse=True)

class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()
        self.llm_service = AzureOpenAIService()

    def ask_document(self, question: str, owner_id: int) -> dict:
        query_embedding = (
            self.embedding_service.generate_query_embeddings(question)
        )
        retrieved_results = self.vector_store.search(query_embedding, top_k=10, owner_id=owner_id)

        results = rerank_results(question, retrieved_results)
        if results:
            best_score = results[0]["rerank_score"]
            results = [ item for item in results
            if item["rerank_score"] >= max(0.20, best_score * 0.75)]
            results = results[:3]

        if not results:
            return {
                "answer": "No relevant information found.",
                "sources": []
            }
        context_parts = []
        sources = []

        for result in results:
            metadata = result.get("metadata", {})
            source = metadata.get("document_name", "Unknown")
            page = metadata.get("page_number", "Unknown")
            text = result.get("text", "")
            context_parts.append(f"Source: {source}, Page: {page}\n{text}")

            sources.append({
                "document_name": source,
                "page_number": page,
                "text": text
            })
        context = "\n\n".join(context_parts)
        answer = self.llm_service.generate_answer(question=question, context=context)

        return {
            "answer": answer,
            "sources": sources
        }