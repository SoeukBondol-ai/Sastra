"""Database tables; schema changes are applied through Alembic migrations."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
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
