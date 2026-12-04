from app.services.embedding_service import EmbeddingService


def test_embedding_dimensions_and_query(monkeypatch):
    service = EmbeddingService()

    def mock_embed(self, texts):
        assert texts
        return [[0.1, 0.2, 0.3] for _ in texts]

    monkeypatch.setattr(EmbeddingService, "_embed", mock_embed)

    embeddings = service.generate_embeddings([
        "Employees are entitled to 18 days of paid leave annually.",
        "Employees must submit leave requests 3 working days in advance.",
    ])
    query_embedding = service.generate_query_embeddings("How many paid leaves can employees take?")

    assert len(embeddings) == 2
    assert all(len(vector) == len(query_embedding) for vector in embeddings)