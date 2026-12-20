from typing import List, Optional
import json
import math

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session, engine, Base
from app.api.v1.models import DocumentChunk, Document


# Request models
class ChunkCreate(BaseModel):
    document_id: str
    chunk_index: int
    content: str
    embedding: List[float]


class DocumentCreate(BaseModel):
    document_id: str
    title: str
    source_path: str
    chunks: List[dict]


class EmbedRequest(BaseModel):
    text: str
    dim: int = 768


class EmbedBatchRequest(BaseModel):
    texts: List[str]
    dim: int = 768


class SimilarityRequest(BaseModel):
    text1: str
    text2: str
    dim: int = 768


router = APIRouter(prefix="/vector", tags=["vector"])


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two vectors."""
    if not a or not b:
        return 0.0
    if len(a) != len(b):
        raise ValueError("Vectors must have the same dimension")
    
    dot_product = sum(x * y for x, y in zip(a, b))
    magnitude_a = math.sqrt(sum(x * x for x in a))
    magnitude_b = math.sqrt(sum(x * x for x in b))
    
    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0
    
    return dot_product / (magnitude_a * magnitude_b)


@router.post("/chunks", response_model=dict, summary="Store a document chunk with embedding")
async def store_chunk(
    payload: ChunkCreate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Store a document chunk with its embedding vector.

    The embedding is stored as a JSON string for SQLite compatibility.
    If a chunk with the same document_id and chunk_index exists, it is updated.
    """
    emb_str = json.dumps(payload.embedding)

    # Check if chunk already exists
    result = await session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == payload.document_id,
            DocumentChunk.chunk_index == payload.chunk_index,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.content = payload.content
        existing.embedding = emb_str
    else:
        chunk = DocumentChunk(
            document_id=payload.document_id,
            chunk_index=payload.chunk_index,
            content=payload.content,
            embedding=emb_str,
        )
        session.add(chunk)

    await session.commit()
    return {"status": "stored", "document_id": payload.document_id, "chunk_index": payload.chunk_index}


@router.post("/documents", response_model=dict, summary="Store a document with chunks")
async def store_document(
    payload: DocumentCreate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Store a document with its chunked content and embeddings.

    Each chunk dict should have: chunk_index, content, embedding (list of floats).
    Uses upsert semantics - if document exists, chunks are updated.
    """
    # Upsert: insert or update document
    result = await session.execute(
        select(Document).where(Document.id == payload.document_id)
    )
    existing_doc = result.scalar_one_or_none()

    if existing_doc:
        existing_doc.title = payload.title
        existing_doc.source_path = payload.source_path
        # Remove existing chunks for this document
        await session.execute(
            DocumentChunk.__table__.delete().where(
                DocumentChunk.document_id == payload.document_id
            )
        )
    else:
        existing_doc = Document(
            id=payload.document_id,
            title=payload.title,
            source_path=payload.source_path,
        )
        session.add(existing_doc)

    # Add new chunks
    for chunk_data in payload.chunks:
        emb_str = json.dumps(chunk_data["embedding"])
        chunk = DocumentChunk(
            document_id=payload.document_id,
            chunk_index=chunk_data["chunk_index"],
            content=chunk_data["content"],
            embedding=emb_str,
        )
        session.add(chunk)

    await session.commit()
    return {"status": "stored", "document_id": payload.document_id, "chunks": len(payload.chunks)}


@router.get("/chunks", response_model=List[dict], summary="Search document chunks by similarity")
async def search_chunks(
    query_embedding: str,
    document_id: str | None = None,
    limit: int = 10,
    session: AsyncSession = Depends(get_session),
) -> List[dict]:
    """Search document chunks by vector similarity using cosine distance.

    query_embedding: comma-separated floats, e.g. "0.1,0.2,0.3"
    Accepts optional brackets: "[0.1,0.2,0.3]" will be stripped.
    """
    # Strip brackets if present
    q = query_embedding.strip()
    if q.startswith("[") and q.endswith("]"):
        q = q[1:-1]
    # Parse comma-separated floats (handle spaces)
    emb_list = [float(x.strip()) for x in q.split(",") if x.strip()]
    
    # Fetch all document chunks (optionally filtered by document_id)
    where_clause = ""
    params = {}
    if document_id:
        where_clause = " WHERE document_id = :doc_id"
        params["doc_id"] = document_id
    
    result = await session.execute(
        text(f"SELECT id, document_id, chunk_index, content, embedding FROM document_chunks{where_clause}")
    )
    rows = result.mappings().all()
    
    # Compute cosine similarity in Python
    results = []
    for row in rows:
        stored_emb = json.loads(row["embedding"])
        if len(stored_emb) == len(emb_list):
            sim = cosine_similarity(emb_list, stored_emb)
            results.append({
                "id": row["id"],
                "document_id": row["document_id"],
                "chunk_index": row["chunk_index"],
                "content": row["content"],
                "similarity_score": round(sim, 6),
            })
    
    # Sort by similarity score descending
    results.sort(key=lambda x: x["similarity_score"], reverse=True)
    
    # Return top N
    return results[:limit]


@router.get("/documents", response_model=List[dict], summary="List all documents")
async def list_documents(session: AsyncSession = Depends(get_session)) -> List[dict]:
    """List all indexed documents."""
    # Count chunks per document using a separate query to avoid ORM lazy loading
    result = await session.execute(
        select(DocumentChunk.document_id, func.count().label("chunk_count"))
        .group_by(DocumentChunk.document_id)
    )
    chunk_counts = {row.document_id: row.chunk_count for row in result.all()}

    result = await session.execute(select(Document).order_by(Document.id))
    documents = result.scalars().all()

    return [
        {
            "id": doc.id,
            "title": doc.title,
            "source_path": doc.source_path,
            "chunks": chunk_counts.get(doc.id, 0),
        }
        for doc in documents
    ]


@router.post("/initialize", response_model=dict, summary="Initialize vector extension")
async def initialize_vector_extension(session: AsyncSession = Depends(get_session)) -> dict:
    """Initialize vector extension or ensure schema exists."""
    await session.run_sync(Base.metadata.create_all)
    return {
        "status": "initialized",
        "note": "Vector schema initialized; using cosine similarity",
    }


from app.core.embedding import deterministic_embedding, text_similarity


@router.post("/embed", response_model=dict, summary="Generate deterministic embedding for text")
async def generate_embedding(
    request: EmbedRequest,
) -> dict:
    """Generate a deterministic embedding for the given text.

    Useful for offline/development mode when no LLM key is available.
    The embedding is reproducible for the same input text.

    Returns:
        dict with 'embedding' (List[float]) and 'text' (str).
    """
    embedding = deterministic_embedding(request.text, dim=request.dim)
    return {"embedding": embedding, "text": request.text, "dimension": request.dim, "mode": "deterministic"}


@router.post("/embed-batch", response_model=dict, summary="Generate deterministic embeddings for multiple texts")
async def generate_batch_embedding(
    request: EmbedBatchRequest,
) -> dict:
    """Generate deterministic embeddings for a list of texts.

    Useful for batch processing in offline/development mode.

    Returns:
        dict with 'embeddings' (List[List[float]]) and 'count'.
    """
    embeddings = [deterministic_embedding(t, dim=request.dim) for t in request.texts if t and t.strip()]
    return {
        "embeddings": embeddings,
        "count": len(embeddings),
        "dimension": request.dim,
        "mode": "deterministic",
    }


@router.post("/similarity", response_model=dict, summary="Compute text similarity using deterministic embeddings")
async def compute_similarity(
    request: SimilarityRequest,
) -> dict:
    """Compute cosine similarity between two texts using deterministic embeddings.

    Useful for development/offline mode without LLM key.

    Returns:
        dict with 'similarity_score' (float in [-1, 1]) and both input texts.
    """
    score = text_similarity(request.text1, request.text2, dim=request.dim)
    return {
        "similarity_score": score,
        "text1": request.text1,
        "text2": request.text2,
        "mode": "deterministic",
    }
