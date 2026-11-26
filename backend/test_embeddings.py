from app.services.embedding_service import EmbeddingService

embedding_service = EmbeddingService()
texts = [
    "Employees are entitled to 18 days of paid leave annually.",
    "Employees must submit leave requests 3 working days in advance.",
    "Emergency leave requires manager approval."
]

embeddings = embedding_service.generate_embeddings(texts)

print("\n Document Embeddings")
for index, embedding in enumerate(embeddings, start=1):
    print(f"\n--- Embedding {index} ---")
    print("Vector dimensions:", len(embedding))
    print("First 10 values:", embedding[:10])

query = "How many paid leaves can employees take?"

query_embedding = embedding_service.generate_query_embeddings(query)

print("\n--- Query Embedding ---")
print("Vector dimensions:", len(query_embedding))
print("First 10 values:", query_embedding[:10])

assert all(
    len(vector) == len(query_embedding)
    for vector in embeddings
)

print("\nSUCCESS: Embeddings generated!")