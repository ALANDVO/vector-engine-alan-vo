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
