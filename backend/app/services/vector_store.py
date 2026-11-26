import chromadb
from pathlib import Path

class VectorStore:
    def __init__(self):
        db_path = Path(__file__).resolve().parents[2] / "chroma_db"

        self.client = chromadb.PersistentClient(path=str(db_path))

        self.collection = self.client.get_or_create_collection(
            name = "enterprise_documents",
            metadata = {"hnsw:space": "cosine"}
        )

    def add_documents(self, chunks, embeddings):
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings must have the same length.")

        if not chunks:
            raise ValueError("No chunks provided.")

        ids = []
        documents = []
        metadatas = []

        for index, chunk in enumerate(chunks):
            ids.append(f"{chunk['document_name']}_{chunk['chunk_id']}")
            documents.append(chunk["text"])
            metadata = {"document_name": chunk["document_name"], "chunk_id": chunk["chunk_id"]}

            if chunk.get("page_number") is not None:
                metadata["page_number"] = chunk["page_number"]
                
            metadatas.append(metadata)
        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

        return len(ids)

    def search(self, query_embedding, top_k=3):
        results = self.collection.query(
            query_embeddings=[query_embedding], n_results=top_k, include=[
                "documents", "metadatas", "distances"
            ]
        )
        search_results = []
        for i in range(len(results["documents"][0])):
            search_results.append({
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i]
            })
        return search_results

    def list_documents(self):
        """ Return all unique uploaded documents."""
        results = self.collection.get(include=["metadatas"])
        documents = {}
        for metadata in results.get("metadatas", []):
            if not metadata:
                continue
            name= metadata.get("document_name")

            if not name:
                continue

            if name not in documents:
                documents[name] = {"document_name": name, "total_chunks": 0, "pages": set()}
                documents[name]["total_chunks"] += 1
                page = metadata.get("page_number")
                if page is not None:
                    documents[name]["pages"].add(page)
        output = []

        for document in documents.values():
            document["pages"] = sorted(document["pages"])
            output.append(document)
        return output

    def get_document(self, document_name: str):
        """ Get details and chunks of a specific document."""
        results = self.collection.get(where={"document_name": document_name}, include=["metadatas", "documents"])
        if not results["ids"]:
            return None

        chunks = []
        for chunk_id, text, metadata in zip(results["ids"], results["documents"], results["metadatas"]):
            chunks.append({
                "chunk_id": chunk_id,
                "page_number": metadata.get("page_number"),
                "text": text
            })
        return {
            "document_name": document_name,
            "total_chunks": len(chunks),
            "chunks": chunks
        }

    def delete_document(self, document_name: str):
        """ Delete all vectors belonging to a document."""
        results = self.collection.get(where={"document_name": document_name}, include=["metadatas"])
        ids = results["ids"]
        if not ids:
            return 0

        self.collection.delete(ids=ids)

        return len(ids)