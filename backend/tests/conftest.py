"""Shared API test helpers and PDF fixtures containing only synthetic content."""

import asyncio
from collections.abc import Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from io import BytesIO
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from app.database import get_document_repository
from app.extraction import ExtractedDocument, ExtractedPage
from app.main import create_app
from app.retrieval import CandidateChunk, SearchHit, document_chunks, rank_bm25
from app.settings import load_settings
from app.storage import DocumentMetadata, StoredDocument


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def api_client():
    @asynccontextmanager
    async def running_client():
        app = create_app()
        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                yield client

    return running_client


class MemoryDocumentRepository:
    """A small test double; actual persistence is tested against PostgreSQL."""

    def __init__(self):
        self.documents: list[StoredDocument] = []
        self.chunks: list[CandidateChunk] = []

    def save(
        self, document: ExtractedDocument, filename: str, size_bytes: int
    ) -> DocumentMetadata:
        metadata = DocumentMetadata(
            document_id=document.document_id,
            filename=filename,
            size_bytes=size_bytes,
            page_count=len(document.pages),
            created_at=datetime.now(UTC),
            status=document.status,
            warning_count=document.warning_count,
        )
        self.documents.insert(0, StoredDocument(metadata, document.pages))
        self.chunks.extend(
            CandidateChunk(chunk, filename) for chunk in document_chunks(document)
        )
        return metadata

    def list_documents(self, limit: int, offset: int) -> tuple[DocumentMetadata, ...]:
        return tuple(d.metadata for d in self.documents[offset : offset + limit])

    def get_document(self, document_id: UUID) -> StoredDocument | None:
        return next(
            (d for d in self.documents if d.metadata.document_id == document_id), None
        )

    def get_page(self, document_id: UUID, page_number: int) -> ExtractedPage | None:
        document = self.get_document(document_id)
        if document is None or not 1 <= page_number <= len(document.pages):
            return None
        return document.pages[page_number - 1]

    def search(self, query_terms: Sequence[str], limit: int) -> tuple[SearchHit, ...]:
        query = set(query_terms)
        candidates = [c for c in self.chunks if query & set(c.chunk.terms)]
        average = (
            sum(len(c.chunk.terms) for c in self.chunks) / len(self.chunks)
            if self.chunks
            else 0.0
        )
        return tuple(
            rank_bm25(query_terms, candidates, len(self.chunks), average, limit)
        )


@pytest.fixture
def memory_repository():
    return MemoryDocumentRepository()


DOCUMENTS_URL = "/api/v1/documents"


class DocumentsApi:
    """Synchronous helpers for one app instance backed by the memory repository."""

    def __init__(self, app):
        self.app = app

    def request(self, method, url=DOCUMENTS_URL, **kwargs):
        async def send():
            async with AsyncClient(
                transport=ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(send())

    def post(self, **kwargs):
        return self.request("POST", **kwargs)

    def upload(self, data, name="sample.pdf", media_type="application/pdf"):
        return self.post(files={"file": (name, data, media_type)})

    def list_documents(self, **kwargs):
        return self.request("GET", **kwargs)


@pytest.fixture
def make_api(memory_repository):
    def build(*, repository=memory_repository, **settings):
        app = create_app(replace(load_settings(), **settings))
        if repository is not None:
            app.dependency_overrides[get_document_repository] = lambda: repository
        return DocumentsApi(app)

    return build


@pytest.fixture
def api(make_api):
    return make_api()


def make_text_pdf(text_pages: Sequence[str]) -> bytes:
    """Map two-byte character codes to Unicode, including Khmer combining marks."""
    writer = PdfWriter()
    characters = sorted(set("".join(text_pages)))
    mapping = "\n".join(
        f"<{ord(character):04X}> <{character.encode('utf-16-be').hex()}>"
        for character in characters
    )
    cmap = DecodedStreamObject()
    cmap.set_data(
        (
            "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /SastraFixture def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            f"{len(characters)} beginbfchar\n{mapping}\nendbfchar\n"
            "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend"
        ).encode("ascii")
    )
    descendant = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/CIDFontType2"),
            NameObject("/BaseFont"): NameObject("/SastraFixture"),
            NameObject("/CIDSystemInfo"): DictionaryObject(
                {
                    NameObject("/Registry"): TextStringObject("Adobe"),
                    NameObject("/Ordering"): TextStringObject("Identity"),
                    NameObject("/Supplement"): NumberObject(0),
                }
            ),
        }
    )
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type0"),
            NameObject("/BaseFont"): NameObject("/SastraFixture"),
            NameObject("/Encoding"): NameObject("/Identity-H"),
            NameObject("/DescendantFonts"): ArrayObject([descendant]),
            NameObject("/ToUnicode"): cmap,
        }
    )
    for text in text_pages:
        page = writer.add_blank_page(width=300, height=300)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        content = DecodedStreamObject()
        content.set_data(
            f"BT /F1 12 Tf 10 200 Td <{text.encode('utf-16-be').hex()}> Tj ET".encode(
                "ascii"
            )
        )
        page[NameObject("/Contents")] = content

    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def text_pdf() -> Callable[[Sequence[str]], bytes]:
    return make_text_pdf


@pytest.fixture
def image_pdf() -> bytes:
    """An image-only page, with no text layer for the extractor or OCR to read."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=100, height=100)
    image = DecodedStreamObject()
    image.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(1),
            NameObject("/Height"): NumberObject(1),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        }
    )
    image.set_data(b"\x00\x00\x00")
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/XObject"): DictionaryObject({NameObject("/Image1"): image})}
    )
    content = DecodedStreamObject()
    content.set_data(b"q 100 0 0 100 0 0 cm /Image1 Do Q")
    page[NameObject("/Contents")] = content
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
