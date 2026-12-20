"""
Deterministic embedding utility for offline/vector search without LLM key.

Provides a reproducible hash-based embedding function that can be used
when no LLM API key is available. The embedding is deterministic for a
given input text, enabling consistent similarity search in development
and test environments.
"""
import hashlib
import json
from typing import List


def deterministic_embedding(text: str, dim: int = 768) -> List[float]:
    """Generate a deterministic embedding from text using SHA-256 hashing.

    The same input text always produces the same embedding vector, enabling
    consistent similarity search without requiring an LLM key. The output
    is a float list of the specified dimension (default 768), normalized
    to unit length for cosine similarity use.

    Args:
        text: Input text to embed.
        dim: Output vector dimensionality.

    Returns:
        List of floats representing the embedding vector.
    """
    if not text or not text.strip():
        return [0.0] * dim

    # Hash the text to get deterministic bytes
    hash_bytes = hashlib.sha256(text.encode("utf-8")).digest()

    # Convert hash bytes to float values in [-1, 1] range
    # Use first 4 bytes per float (32-bit), generating `dim` floats
    embeddings: List[float] = []
    for i in range(dim):
        # Extract 4 bytes and interpret as signed 32-bit float
        byte_offset = i * 4
        if byte_offset + 4 > len(hash_bytes):
            # Pad with zeros if we run out of hash bytes (extremely unlikely
            # with SHA-256 and reasonable dim values)
            embeddings.append(0.0)
            continue
        raw = hash_bytes[byte_offset:byte_offset + 4]
        # Convert to integer, then normalize to [-1, 1]
        int_val = int.from_bytes(raw, "big", signed=False)
        # Map [0, 2^32-1] to [-1, 1]
        float_val = (int_val / (2**32 - 1)) * 2.0 - 1.0
        embeddings.append(float_val)

    # Normalize to unit length for cosine similarity
    magnitude = sum(v * v for v in embeddings) ** 0.5
    if magnitude > 0:
        embeddings = [v / magnitude for v in embeddings]

    return embeddings


def text_similarity(text1: str, text2: str, dim: int = 768) -> float:
    """Compute cosine similarity between two texts using deterministic embeddings.

    Args:
        text1: First input text.
        text2: Second input text.
        dim: Embedding dimensionality.

    Returns:
        Cosine similarity score in [-1, 1], where 1 means identical direction.
    """
    emb1 = deterministic_embedding(text1, dim)
    emb2 = deterministic_embedding(text2, dim)

    dot_product = sum(a * b for a, b in zip(emb1, emb2))
    return dot_product
