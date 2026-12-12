from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func,
    event,
)
from sqlalchemy.orm import relationship, Session

from app.core.database import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String, ForeignKey("documents.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(Text, nullable=False)  # stored as JSON string
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Document relationship (back_populates from Document side)
    document = relationship("Document", back_populates="chunks")


class Document(Base):
    __tablename__ = "documents"

    id = Column(String, primary_key=True, index=True)
    title = Column(String, nullable=False)
    source_path = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Chunks relationship (back_populates from DocumentChunk side)
    chunks = relationship("DocumentChunk", order_by="DocumentChunk.chunk_index", back_populates="document")
