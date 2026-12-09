"""Typed document persistence with one transaction per uploaded document."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.extraction import ExtractedDocument
from app.tables import DocumentRow, PageRow

DocumentStatus = Literal["ready", "extraction_limited"]


class StorageUnavailable(Exception):
    """Storage failed; database diagnostics must not be sent to the client."""


@dataclass(frozen=True)
class DocumentMetadata:
    document_id: UUID
    filename: str
    size_bytes: int
    page_count: int
    created_at: datetime
    status: DocumentStatus
    warning_count: int


class DocumentRepository(Protocol):
    def save(
        self, document: ExtractedDocument, filename: str, size_bytes: int
    ) -> DocumentMetadata: ...

    def list_documents(
        self, limit: int, offset: int
    ) -> tuple[DocumentMetadata, ...]: ...


def metadata_from_row(row: DocumentRow) -> DocumentMetadata:
    return DocumentMetadata(
        document_id=row.document_id,
        filename=row.filename,
        size_bytes=row.size_bytes,
        page_count=row.page_count,
        created_at=row.created_at,
        status=row.status,
        warning_count=row.warning_count,
    )


class SqlDocumentRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions

    def save(
        self, document: ExtractedDocument, filename: str, size_bytes: int
    ) -> DocumentMetadata:
        warning_count = sum(page.warning is not None for page in document.pages)
        row = DocumentRow(
            document_id=document.document_id,
            filename=filename,
            size_bytes=size_bytes,
            page_count=len(document.pages),
            status="extraction_limited" if warning_count else "ready",
            warning_count=warning_count,
        )
        try:
            with self.sessions.begin() as session:
                session.add(row)
                # Insert the parent before its pages; rollback covers both inserts.
                session.flush()
                session.add_all(
                    PageRow(
                        document_id=document.document_id,
                        page_number=page.page_number,
                        text=page.text,
                        warning=page.warning,
                    )
                    for page in document.pages
                )
                metadata = metadata_from_row(row)
            return metadata
        except SQLAlchemyError:
            raise StorageUnavailable from None

    def list_documents(self, limit: int, offset: int) -> tuple[DocumentMetadata, ...]:
        statement = (
            select(DocumentRow)
            .order_by(DocumentRow.created_at.desc(), DocumentRow.document_id.desc())
            .limit(limit)
            .offset(offset)
        )
        try:
            with self.sessions() as session:
                return tuple(
                    metadata_from_row(row) for row in session.scalars(statement)
                )
        except SQLAlchemyError:
            raise StorageUnavailable from None
