import httpx
from app.core.config import settings

class EmbeddingService:
    def __init__(self):
        self.endpoint = settings.azure_embedding_endpoint
        self.headers = {
            "api-key": settings.azure_embedding_api_key,
            "Content-Type": "application/json",
        }

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            raise ValueError("Input texts list cannot be empty.")

        response = httpx.post(
            self.endpoint,
            headers=self.headers,
            json={"input": texts},
            timeout=60.0,
        )
        response.raise_for_status()
        result = response.json()

        if "data" not in result:
            raise ValueError("Embedding API response does not contain 'data'.")
            
        data = result["data"]
        data.sort(key=lambda item: item["index"])
        embeddings = [item["embedding"] for item in data]
        if len(embeddings) != len(texts):
            raise ValueError("Number of embeddings does not match input texts.")
        return embeddings

    def generate_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Convert multiple text chunks into numerical vectors using Azure OpenAI."""
        return self._embed(texts)

    def generate_query_embeddings(self, query: str) -> list[float]:
        """Generate an embedding for a user query using Azure OpenAI."""
        if not query.strip():
            raise ValueError("Query cannot be empty.")
        return self._embed([query])[0]
