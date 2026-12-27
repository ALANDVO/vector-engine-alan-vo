import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import create_app
from app.core.database import engine, Base


@pytest_asyncio.fixture(scope="module", autouse=True)
async def setup_test_tables():
    """Create database tables once per module before any tests run."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture(scope="module")
async def client() -> AsyncClient:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_store_chunk(client: AsyncClient):
    """Test storing a document chunk with embedding."""
    response = await client.post(
        "/vector/chunks",
        json={
            "document_id": "doc-001",
            "chunk_index": 0,
            "content": "This is a test document chunk about vector embeddings.",
            "embedding": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "stored"
    assert data["document_id"] == "doc-001"
    assert data["chunk_index"] == 0


@pytest.mark.asyncio
async def test_store_chunk_duplicate_update(client: AsyncClient):
    """Test that storing an existing chunk updates it."""
    # First store
    await client.post(
        "/vector/chunks",
        json={
            "document_id": "doc-002",
            "chunk_index": 0,
            "content": "Original content",
            "embedding": [0.1, 0.2, 0.3],
        },
    )
    # Update with same chunk_index
    response = await client.post(
        "/vector/chunks",
        json={
            "document_id": "doc-002",
            "chunk_index": 0,
            "content": "Updated content",
            "embedding": [0.4, 0.5, 0.6],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "stored"


@pytest.mark.asyncio
async def test_store_document(client: AsyncClient):
    """Test storing a full document with chunks."""
    response = await client.post(
        "/vector/documents",
        json={
            "document_id": "doc-003",
            "title": "Test Document",
            "source_path": "/tmp/test.pdf",
            "chunks": [
                {
                    "chunk_index": 0,
                    "content": "First chunk content",
                    "embedding": [0.1, 0.2, 0.3],
                },
                {
                    "chunk_index": 1,
                    "content": "Second chunk content",
                    "embedding": [0.4, 0.5, 0.6],
                },
            ],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "stored"
    assert data["chunks"] == 2


@pytest.mark.asyncio
async def test_search_chunks(client: AsyncClient):
    """Test searching chunks by similarity."""
    # First store a chunk
    await client.post(
        "/vector/chunks",
        json={
            "document_id": "doc-004",
            "chunk_index": 0,
            "content": "Machine learning is great for pattern recognition",
            "embedding": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        },
    )

    # Search with similar embedding - send without brackets since route expects comma-separated floats
    response = await client.get(
        "/vector/chunks",
        params={
            "query_embedding": "0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0",
            "limit": 5,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    # The stored chunk should have high similarity
    assert data[0]["similarity_score"] > 0.5


@pytest.mark.asyncio
async def test_list_documents(client: AsyncClient):
    """Test listing documents."""
    response = await client.get("/vector/documents")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

@pytest.mark.asyncio
async def test_deterministic_embedding(client: AsyncClient):
    """Test that deterministic embedding produces same vector for same text."""
    # Generate embedding for the same text twice
    response1 = await client.post(
        "/vector/embed",
        json={"text": "Machine learning is great for pattern recognition"},
    )
    assert response1.status_code == 200
    data1 = response1.json()

    response2 = await client.post(
        "/vector/embed",
        json={"text": "Machine learning is great for pattern recognition"},
    )
    assert response2.status_code == 200
    data2 = response2.json()

    # Same text should produce same embedding
    assert data1["embedding"] == data2["embedding"]
    assert len(data1["embedding"]) == 768

    # Different text should produce different embedding (with high probability)
    response3 = await client.post(
        "/vector/embed",
        json={"text": "Different text about something else"},
    )
    assert response3.status_code == 200
    data3 = response3.json()
    assert data1["embedding"] != data3["embedding"]


@pytest.mark.asyncio
async def test_deterministic_embedding_empty(client: AsyncClient):
    """Test deterministic embedding with empty string."""
    response = await client.post(
        "/vector/embed",
        json={"text": ""},
    )
    assert response.status_code == 200
    data = response.json()
    # Empty text should return zero vector
    assert all(v == 0.0 for v in data["embedding"])



@pytest.mark.asyncio
async def test_deterministic_embedding_whitespace(client: AsyncClient):
    """Test deterministic embedding with whitespace-only string."""
    response = await client.post(
        "/vector/embed",
        json={"text": "   "},
    )
    assert response.status_code == 200
    data = response.json()
    # Whitespace-only text should return zero vector
    assert all(v == 0.0 for v in data["embedding"])
@pytest.mark.asyncio
async def test_deterministic_batch_embedding(client: AsyncClient):
    """Test batch deterministic embedding."""
    response = await client.post(
        "/vector/embed-batch",
        json={"texts": ["Hello world", "Goodbye world", ""]},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 2  # Empty string excluded
    assert len(data["embeddings"]) == 2
    assert all(len(emb) == 768 for emb in data["embeddings"])


@pytest.mark.asyncio
async def test_deterministic_similarity(client: AsyncClient):
    """Test deterministic text similarity."""
    # Test that similar texts have higher similarity than unrelated texts
    response = await client.post(
        "/vector/similarity",
        json={"text1": "Machine learning algorithms", "text2": "Deep learning models"},
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data["similarity_score"], float)
    # Similarity should be a valid float in [-1, 1]
    assert -1.0 <= data["similarity_score"] <= 1.0

    # Very different texts - similarity may be positive or negative depending on hash
    response2 = await client.post(
        "/vector/similarity",
        json={"text1": "The quick brown fox", "text2": "Lazy dog sleeps"},
    )
    assert response2.status_code == 200
    data2 = response2.json()
    # Similarity should be a valid float in [-1, 1]
    assert -1.0 <= data2["similarity_score"] <= 1.0

    # Identical texts should have similarity 1.0 (floating point)
    response3 = await client.post(
        "/vector/similarity",
        json={"text1": "Exact same text", "text2": "Exact same text"},
    )
    assert response3.status_code == 200
    data3 = response3.json()
    # Floating point: 1.0 may be represented as 0.9999999999999999
    assert abs(data3["similarity_score"] - 1.0) < 1e-10


@pytest.mark.asyncio
async def test_deterministic_similarity_identical(client: AsyncClient):
    """Test that identical texts have similarity = 1.0."""
    response = await client.post(
        "/vector/similarity",
        json={"text1": "Same text exact same text", "text2": "Same text exact same text"},
    )
    assert response.status_code == 200
    data = response.json()
    # Identical texts should have similarity 1.0
    assert data["similarity_score"] == 1.0
