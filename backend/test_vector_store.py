from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore

embedding_service = EmbeddingService()
vector_store = VectorStore()

chunks = [ {
    "chunk_id": 1,
    "document_name": "company_policy.txt",
    "page_number": 1,
    "text": "Employees receive 18 days of paid leave annually."
    },
    {
        "chunk_id": 2,
        "document_name": "company_policy.txt",
        "page_number": 1,
        "text": "Leave requests must be submitted 3 working days in advance."
    },
    {
        "chunk_id": 3,
        "document_name": "company_policy.txt",
        "page_number": 1,
        "text": "Emergency leave requires manager approval."
    }
]

texts = [chunk["text"] for chunk in chunks]

embeddings = embedding_service.generate_embeddings(texts)
print("Embeddings generated:", len(embeddings))

count = vector_store.add_documents(chunks, embeddings)
print("Chunks stored in ChromaDB:", count)

query = "How many paid leaves can employees take?"

query_embedding = embedding_service.generate_query_embeddings(query)
results = vector_store.search(query_embedding, top_k=3)
print("\nSEMANTIC SEARCH RESULTS")
for i in range(len(results["ids"][0])):
    print("\nRank:", i+1)
    print("Document:", results["documents"][0][i])
    print("Metadata:", results["metadatas"][0][i])
    print("Distance:", results["distances"][0][i])