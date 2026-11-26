from app.services.embedding_service import EmbeddingService
from app.services.similarity_service import cosine_similarity

service = EmbeddingService()

texts = [
    "Employees are entitled to 18 days of paid leave annually.",
    "Employees must submit leave requests 3 working days in advance.",
    "Emergency leave requires manager approval."
]

document_embeddings = service.generate_embeddings(texts)

query = "How many paid leaves can employees take?"

query_embedding = service.generate_query_embeddings(query)

print("\nSEMANTIC SEARCH RESULTS")

results = []

for i, embedding in enumerate(document_embeddings):
    score = cosine_similarity(query_embedding, embedding)
    results.append({
        "text": texts[i],
        "score": score
    })

results.sort(key=lambda item: item["score"], reverse=True)

for rank, result in enumerate(results, start=1):
    print(f"\nRank: {rank}")
    print(f"Similarity: {result['score']:.4f}")
    print(f"Document: {result['text']}")