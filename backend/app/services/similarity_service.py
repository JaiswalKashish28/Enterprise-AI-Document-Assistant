import numpy as np 

def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    """
    Calculate the cosine similarity between two vectors.

    Args:
        vector_a (list[float]): The first vector.
        vector_b (list[float]): The second vector.

    Returns:
        float: The cosine similarity between the two vectors.
    """
    # Convert lists to numpy arrays
    a = np.array(vector_a)
    b = np.array(vector_b)

    if a.shape != b.shape:
        raise ValueError("Vector dimensions must match.")

    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)

    # Handle the case where either vector is zero
    if norm_a == 0 or norm_b == 0:
        raise ValueError("Zero vectors are not supported.")

    # Calculate cosine similarity
    similarity = np.dot(a, b) / (norm_a * norm_b)

    return float(similarity) 