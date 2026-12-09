"""Database tables; schema changes are applied through Alembic migrations."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.extraction import DocumentStatus, PageWarning


class Base(DeclarativeBase):
    pass


class DocumentRow(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="documents_positive_size"),
        CheckConstraint("page_count > 0", name="documents_positive_page_count"),
        CheckConstraint(
            "status IN ('ready', 'extraction_limited')", name="documents_valid_status"
        ),
        CheckConstraint(
            "warning_count >= 0 AND warning_count <= page_count",
            name="documents_valid_warning_count",
        ),
        Index("ix_documents_created_at_id", "created_at", "document_id"),
    )

    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    page_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[DocumentStatus] = mapped_column(String(32))
    warning_count: Mapped[int]


class PageRow(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        CheckConstraint("page_number > 0", name="pages_positive_number"),
        CheckConstraint(
            "warning IS NULL OR warning IN "
            "('no_extractable_text', 'text_extraction_failed')",
            name="pages_valid_warning",
        ),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.document_id", ondelete="CASCADE"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    warning: Mapped[PageWarning | None] = mapped_column(String(32))


class ChunkRow(Base):
    """A keyword-searchable passage that never crosses a page boundary."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "page_number"],
            ["document_pages.document_id", "document_pages.page_number"],
            ondelete="CASCADE",
            name="chunks_page_fkey",
        ),
        CheckConstraint("chunk_index >= 0", name="chunks_nonnegative_index"),
        CheckConstraint(
            "char_start >= 0 AND char_end > char_start", name="chunks_valid_span"
        ),
        CheckConstraint("term_count >= 0", name="chunks_nonnegative_term_count"),
        Index("ix_document_chunks_terms", "terms", postgresql_using="gin"),
    )

    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    page_number: Mapped[int] = mapped_column(primary_key=True)
    chunk_index: Mapped[int] = mapped_column(primary_key=True)
    char_start: Mapped[int]
    char_end: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    terms: Mapped[list[str]] = mapped_column(ARRAY(Text))
    term_count: Mapped[int]
