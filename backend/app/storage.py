"""Typed document persistence with one transaction per uploaded document."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.extraction import DocumentStatus, ExtractedDocument, ExtractedPage
from app.retrieval import (
    CandidateChunk,
    Chunk,
    SearchHit,
    document_chunks,
    rank_bm25,
)
from app.tables import ChunkRow, DocumentRow, PageRow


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


@dataclass(frozen=True)
class StoredDocument:
    metadata: DocumentMetadata
    pages: tuple[ExtractedPage, ...]


class DocumentRepository(Protocol):
    def save(
        self, document: ExtractedDocument, filename: str, size_bytes: int
    ) -> DocumentMetadata: ...

    def list_documents(
        self, limit: int, offset: int
    ) -> tuple[DocumentMetadata, ...]: ...

    def get_document(self, document_id: UUID) -> StoredDocument | None: ...

    def get_page(self, document_id: UUID, page_number: int) -> ExtractedPage | None: ...

    def search(
        self, query_terms: Sequence[str], limit: int
    ) -> tuple[SearchHit, ...]: ...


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


def page_from_row(row: PageRow) -> ExtractedPage:
    return ExtractedPage(row.document_id, row.page_number, row.text, row.warning)


def chunk_rows(chunks: Sequence[Chunk]) -> list[ChunkRow]:
    return [
        ChunkRow(
            document_id=chunk.document_id,
            page_number=chunk.page_number,
            chunk_index=chunk.chunk_index,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            text=chunk.text,
            terms=list(chunk.terms),
            term_count=len(chunk.terms),
        )
        for chunk in chunks
    ]


class SqlDocumentRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions

    @contextmanager
    def session(self, *, write: bool = False) -> Iterator[Session]:
        """Own one session per operation and hide database diagnostics."""
        try:
            if write:
                with self.sessions.begin() as session:
                    yield session
            else:
                with self.sessions() as session:
                    yield session
        except SQLAlchemyError:
            raise StorageUnavailable from None

    def save(
        self, document: ExtractedDocument, filename: str, size_bytes: int
    ) -> DocumentMetadata:
        row = DocumentRow(
            document_id=document.document_id,
            filename=filename,
            size_bytes=size_bytes,
            page_count=len(document.pages),
            status=document.status,
            warning_count=document.warning_count,
        )
        with self.session(write=True) as session:
            session.add(row)
            # Insert parents before children; rollback covers every insert.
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
            session.flush()
            session.add_all(chunk_rows(document_chunks(document)))
            metadata = metadata_from_row(row)
        return metadata

    def list_documents(self, limit: int, offset: int) -> tuple[DocumentMetadata, ...]:
        statement = (
            select(DocumentRow)
            .order_by(DocumentRow.created_at.desc(), DocumentRow.document_id.desc())
            .limit(limit)
            .offset(offset)
        )
        with self.session() as session:
            return tuple(metadata_from_row(row) for row in session.scalars(statement))

    def get_document(self, document_id: UUID) -> StoredDocument | None:
        with self.session() as session:
            row = session.get(DocumentRow, document_id)
            if row is None:
                return None
            pages = session.scalars(
                select(PageRow)
                .where(PageRow.document_id == document_id)
                .order_by(PageRow.page_number)
            )
            return StoredDocument(
                metadata_from_row(row), tuple(page_from_row(page) for page in pages)
            )

    def get_page(self, document_id: UUID, page_number: int) -> ExtractedPage | None:
        with self.session() as session:
            row = session.get(PageRow, (document_id, page_number))
            return page_from_row(row) if row is not None else None

    def search(self, query_terms: Sequence[str], limit: int) -> tuple[SearchHit, ...]:
        terms = sorted(set(query_terms))
        if not terms:
            return ()
        with self.session() as session:
            total, average = session.execute(
                select(func.count(), func.coalesce(func.avg(ChunkRow.term_count), 0))
            ).one()
            rows = session.execute(
                select(ChunkRow, DocumentRow.filename)
                .join(DocumentRow, DocumentRow.document_id == ChunkRow.document_id)
                .where(ChunkRow.terms.overlap(terms))
            )
            candidates = [
                CandidateChunk(
                    Chunk(
                        document_id=row.document_id,
                        page_number=row.page_number,
                        chunk_index=row.chunk_index,
                        char_start=row.char_start,
                        char_end=row.char_end,
                        text=row.text,
                        terms=tuple(row.terms),
                    ),
                    filename,
                )
                for row, filename in rows
            ]
        return tuple(rank_bm25(terms, candidates, total, float(average), limit))

    def rebuild_chunks(self) -> int:
        """Re-chunk every stored page, e.g. after a migration or chunking change."""
        with self.session(write=True) as session:
            session.execute(delete(ChunkRow))
            pages = session.scalars(
                select(PageRow).order_by(PageRow.document_id, PageRow.page_number)
            )
            by_document: dict[UUID, list[ExtractedPage]] = {}
            for page in pages:
                by_document.setdefault(page.document_id, []).append(page_from_row(page))
            rows = [
                row
                for document_id, document_pages in by_document.items()
                for row in chunk_rows(
                    document_chunks(
                        ExtractedDocument(document_id, tuple(document_pages))
                    )
                )
            ]
            session.add_all(rows)
            return len(rows)
