import chromadb
from pathlib import Path


class DocumentReplacementError(RuntimeError):
    """Raised when a vector replacement fails or cannot be rolled back."""


class VectorStore:
    def __init__(self):
        db_path = Path(__file__).resolve().parents[2] / "chroma_db"

        self.client = chromadb.PersistentClient(path=str(db_path))

        self.collection = self.client.get_or_create_collection(
            name="enterprise_documents",
            metadata={"hnsw:space": "cosine"},
        )

    def add_documents(self, chunks, embeddings, owner_id: int):
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings must have the same length.")

        if not chunks:
            raise ValueError("No chunks provided.")

        ids = []
        documents = []
        metadatas = []

        for chunk in chunks:
            ids.append(f"owner_{owner_id}_{chunk['document_name']}_{chunk['chunk_id']}")
            documents.append(chunk["text"])
            metadata = {
                "owner_id": owner_id,
                "document_name": chunk["document_name"],
                "chunk_id": chunk["chunk_id"],
            }

            if chunk.get("page_number") is not None:
                metadata["page_number"] = chunk["page_number"]

            metadatas.append(metadata)

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

        return len(ids)

    def _document_filter(self, document_name: str, owner_id: int):
        return {"$and": [
            {"owner_id": owner_id},
            {"document_name": document_name},
        ]}

    def _get_document_snapshot(self, document_name: str, owner_id: int):
        return self.collection.get(
            where=self._document_filter(document_name, owner_id),
            include=["documents", "metadatas", "embeddings"],
        )

    def restore_document(self, document_name: str, owner_id: int, snapshot):
        current = self.collection.get(
            where=self._document_filter(document_name, owner_id),
            include=["metadatas"],
        )
        if current["ids"]:
            self.collection.delete(ids=current["ids"])

        if snapshot["ids"]:
            self.collection.upsert(
                ids=snapshot["ids"],
                embeddings=snapshot["embeddings"],
                documents=snapshot["documents"],
                metadatas=snapshot["metadatas"],
            )

    def replace_document(self, chunks, embeddings, owner_id: int):
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings must have the same length.")
        if not chunks:
            raise ValueError("No chunks provided.")

        document_names = {chunk["document_name"] for chunk in chunks}
        if len(document_names) != 1:
            raise ValueError("All chunks must belong to the same document.")
        document_name = next(iter(document_names))
        snapshot = self._get_document_snapshot(document_name, owner_id)

        try:
            if snapshot["ids"]:
                self.collection.delete(ids=snapshot["ids"])
            self.add_documents(chunks, embeddings, owner_id)
        except Exception as replacement_error:
            try:
                self.restore_document(document_name, owner_id, snapshot)
            except Exception as rollback_error:
                raise DocumentReplacementError(
                    "Document replacement failed and the previous ChromaDB data could not be restored."
                ) from rollback_error
            raise DocumentReplacementError(
                "Document replacement failed; previous ChromaDB data was restored."
            ) from replacement_error

        return snapshot

    def search(self, query_embedding, top_k=3, owner_id: int | None = None):
        if owner_id is None:
            raise ValueError("owner_id is required for vector search.")

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={"owner_id": owner_id},
            include=["documents", "metadatas", "distances"],
        )
        search_results = []
        for i in range(len(results["documents"][0])):
            search_results.append({
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return search_results

    def list_documents(self, owner_id: int):
        results = self.collection.get(
            where={"owner_id": owner_id},
            include=["metadatas"],
        )
        documents = {}
        for metadata in results.get("metadatas", []):
            if not metadata:
                continue
            name = metadata.get("document_name")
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

    def get_document(self, document_name: str, owner_id: int):
        results = self.collection.get(
            where={"$and": [
                {"owner_id": owner_id},
                {"document_name": document_name},
            ]},
            include=["metadatas", "documents"],
        )
        if not results["ids"]:
            return None

        chunks = []
        for chunk_id, text, metadata in zip(results["ids"], results["documents"], results["metadatas"]):
            chunks.append({
                "chunk_id": chunk_id,
                "page_number": metadata.get("page_number"),
                "text": text,
            })
        return {
            "document_name": document_name,
            "total_chunks": len(chunks),
            "chunks": chunks,
        }

    def delete_document(self, document_name: str, owner_id: int):
        results = self.collection.get(
            where={"$and": [
                {"owner_id": owner_id},
                {"document_name": document_name},
            ]},
            include=["metadatas"],
        )
        ids = results["ids"]
        if not ids:
            return 0

        self.collection.delete(ids=ids)
        return len(ids)
