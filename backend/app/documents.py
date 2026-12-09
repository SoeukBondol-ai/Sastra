import unicodedata
from dataclasses import asdict
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import Message

from app.database import get_document_repository
from app.extraction import (
    DocumentStatus,
    ExtractedPage,
    InvalidPdfError,
    extract_pdf,
)
from app.storage import DocumentMetadata, DocumentRepository

# Form boundaries and part headers around the PDF bytes.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

router = APIRouter(prefix="/documents", tags=["documents"])
# Early clients used /api/documents for upload and listing only.
legacy_router = APIRouter(prefix="/documents")


Repository = Annotated[DocumentRepository, Depends(get_document_repository)]


class DocumentMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    filename: str
    size_bytes: int
    page_count: int
    created_at: datetime
    status: DocumentStatus
    warning_count: int


class DocumentPreview(DocumentMetadataResponse):
    pages: tuple[ExtractedPage, ...]


def bounded_request(request: Request, max_bytes: int) -> Request:
    received = 0

    async def receive() -> Message:
        nonlocal received
        message = await request.receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > max_bytes:
                raise HTTPException(413, "PDF upload exceeds the size limit.")
        return message

    return Request(request.scope, receive)


def display_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    visible = "".join(
        character
        for character in basename
        if unicodedata.category(character) not in {"Cc", "Cf"}
    ).strip(" .")
    return visible[:255] or "document.pdf"


@router.post(
    "",
    response_model=DocumentPreview,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "properties": {"file": {"type": "string", "format": "binary"}},
                    },
                    "encoding": {"file": {"contentType": "application/pdf"}},
                }
            },
        }
    },
)
async def upload_pdf(request: Request, repository: Repository) -> DocumentPreview:
    """Validate, extract and atomically persist one PDF's metadata and pages."""
    content_type = request.headers.get("content-type", "").partition(";")[0]
    if content_type.strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Send the PDF as multipart/form-data.")

    limit = request.app.state.settings.max_pdf_bytes
    limited = bounded_request(request, limit + MULTIPART_OVERHEAD_BYTES)
    async with limited.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile) or upload.size is None:
            raise HTTPException(422, "Provide one PDF in the 'file' field.")
        if upload.size > limit:
            raise HTTPException(413, "PDF upload exceeds the size limit.")
        file_type = (upload.content_type or "").partition(";")[0].strip().lower()
        if file_type != "application/pdf":
            raise HTTPException(415, "The file must use application/pdf.")

        try:
            document = await run_in_threadpool(extract_pdf, upload.file)
        except InvalidPdfError as error:
            raise HTTPException(422, str(error)) from None

        metadata = await run_in_threadpool(
            repository.save,
            document,
            display_filename(upload.filename or ""),
            upload.size,
        )
        return DocumentPreview(**asdict(metadata), pages=document.pages)


@router.get("", response_model=list[DocumentMetadataResponse])
def list_documents(
    repository: Repository,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[DocumentMetadata, ...]:
    """List safe metadata, newest first, without page text or storage paths."""
    return repository.list_documents(limit, offset)


DOCUMENT_NOT_FOUND = "Document not found."
NOT_FOUND = {404: {"description": "No stored document or page has this reference."}}


@router.get("/{document_id}", response_model=DocumentPreview, responses=NOT_FOUND)
def get_document(document_id: UUID, repository: Repository) -> DocumentPreview:
    """Return stored metadata and every page's text and warning, in page order."""
    stored = repository.get_document(document_id)
    if stored is None:
        raise HTTPException(404, DOCUMENT_NOT_FOUND)
    return DocumentPreview(**asdict(stored.metadata), pages=stored.pages)


@router.get(
    "/{document_id}/pages/{page_number}",
    response_model=ExtractedPage,
    responses=NOT_FOUND,
)
def get_page(
    document_id: UUID,
    page_number: Annotated[int, Path(ge=1)],
    repository: Repository,
) -> ExtractedPage:
    """Return one stored page: the source behind a search hit or citation."""
    page = repository.get_page(document_id, page_number)
    if page is None:
        raise HTTPException(404, "Page not found.")
    return page


legacy_router.add_api_route(
    "", upload_pdf, methods=["POST"], response_model=DocumentPreview
)
legacy_router.add_api_route(
    "",
    list_documents,
    methods=["GET"],
    response_model=list[DocumentMetadataResponse],
)
