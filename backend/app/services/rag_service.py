from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore
from app.services.azure_openai_service import AzureOpenAIService

class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()
        self.llm_service = AzureOpenAIService()

    def ask_document(self, question: str) -> dict:
        query_embedding = (
            self.embedding_service.generate_query_embeddings(question)
        )
        results = self.vector_store.search(query_embedding, top_k=3)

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