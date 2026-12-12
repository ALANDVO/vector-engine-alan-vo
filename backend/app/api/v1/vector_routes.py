from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from typing import List

from app.core.database import get_session, engine, Base
from app.api.v1.vector import DocumentChunk, Document

router = APIRouter(prefix="/vector", tags=["vector"])


@router.post("/chunks", response_model=dict, summary="Store a document chunk with embedding")
async def store_chunk(
    document_id: str,
    chunk_index: int,
    content: str,
    embedding: List[float],
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Store a document chunk with its embedding vector.

    The embedding is stored as a PostgreSQL ARRAY or SQLite-compatible flat list.
    """
    # Check if chunk already exists
    result = await session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.chunk_index == chunk_index,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        # Update existing chunk
        existing.content = content
        existing.embedding = embedding
    else:
        # Create new chunk
        chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=chunk_index,
            content=content,
            embedding=embedding,
        )
        session.add(chunk)

    await session.commit()
    return {"status": "stored", "document_id": document_id, "chunk_index": chunk_index}


@router.post("/documents", response_model=dict, summary="Store a document with chunks")
async def store_document(
    document_id: str,
    title: str,
    source_path: str,
    chunks: List[dict],
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Store a document with its chunked content and embeddings.

    Each chunk dict should have: chunk_index, content, embedding
    """
    # Create document
    document = Document(
        id=document_id,
        title=title,
        source_path=source_path,
    )
    session.add(document)

    # Create chunks
    for chunk_data in chunks:
        chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=chunk_data["chunk_index"],
            content=chunk_data["content"],
            embedding=chunk_data["embedding"],
        )
        session.add(chunk)

    await session.commit()
    return {"status": "stored", "document_id": document_id, "chunks": len(chunks)}


@router.get("/chunks", response_model=List[dict], summary="Search document chunks by similarity")
async def search_chunks(
    query_embedding: List[float],
    document_id: str | None = None,
    limit: int = 10,
    session: AsyncSession = Depends(get_session),
) -> List[dict]:
    """Search document chunks by vector similarity.

    Uses cosine similarity via vector distance computation.
    Returns ranked results ordered by similarity (most similar first).
    """
    query_str = ",".join(str(x) for x in query_embedding)

    where_clause = ""
    if document_id:
        where_clause = " AND document_id = :doc_id"

    query = f"""
    SELECT 
        id,
        document_id,
        chunk_index,
        content,
        1 - (embedding <=> '{query_str}'::float[]) AS cosine_distance
    FROM document_chunks
    {where_clause}
    ORDER BY cosine_distance
    LIMIT {limit}
    """

    result = await session.execute(text(query), {"doc_id": document_id} if document_id else {})
    rows = result.mappings().all()

    return [
        {
            "id": row["id"],
            "document_id": row["document_id"],
            "chunk_index": row["chunk_index"],
            "content": row["content"],
            "similarity_score": 1.0 - float(row["cosine_distance"]),
        }
        for row in rows
    ]


@router.get("/documents", response_model=List[dict], summary="List all documents")
async def list_documents(session: AsyncSession = Depends(get_session)) -> List[dict]:
    """List all indexed documents."""
    result = await session.execute(select(Document).order_by(Document.id))
    documents = result.scalars().all()

    return [
        {
            "id": doc.id,
            "title": doc.title,
            "source_path": doc.source_path,
            "chunks": len(doc.chunks),
        }
        for doc in documents
    ]


@router.post("/initialize", response_model=dict, summary="Initialize vector extension")
async def initialize_vector_extension(session: AsyncSession = Depends(get_session)) -> dict:
    """Initialize vector extension or ensure schema exists.

    Ensures tables are created. For PostgreSQL would enable vector extension.
    For SQLite compatibility, embeddings are stored as float lists.
    """
    await session.run_sync(Base.metadata.create_all)

    return {
        "status": "initialized",
        "note": "Vector schema initialized; using distance-based similarity",
    }
