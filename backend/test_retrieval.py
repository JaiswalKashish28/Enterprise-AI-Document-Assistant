from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore

embedding_service = EmbeddingService()
vector_store = VectorStore()

query = "How many paid leaves can employees take?"

query_embedding = embedding_service.generate_query_embeddings(query)
results = vector_store.search(query_embedding, top_k=3)

print("\nSEMANTIC SEARCH RESULTS")

for rank, result in enumerate(results, start=1):
    print(f"\nRank: {rank}")
    print("Text:", result["text"])
    print("Metadata:", result["metadata"])
    print("Distance:",result["distance"])