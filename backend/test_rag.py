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