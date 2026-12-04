import pytest

from app.services.similarity_service import cosine_similarity


def test_cosine_similarity():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_similarity_rejects_invalid_vectors():
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 0.0])

    with pytest.raises(ValueError):
        cosine_similarity([0.0, 0.0], [1.0, 0.0])