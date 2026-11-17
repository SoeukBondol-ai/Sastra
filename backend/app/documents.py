import os
import unicodedata
from dataclasses import asdict
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import Message

from app.database import get_document_repository
from app.extraction import ExtractedPage, InvalidPdfError, extract_pdf
from app.storage import DocumentMetadata, DocumentRepository, DocumentStatus

DEFAULT_MAX_PDF_BYTES = 10 * 1024 * 1024
MULTIPART_OVERHEAD_BYTES = 64 * 1024

router = APIRouter(prefix="/api/documents", tags=["documents"])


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


def configured_max_pdf_bytes() -> int:
    limit = int(os.environ.get("SASTRA_MAX_PDF_BYTES", DEFAULT_MAX_PDF_BYTES))
    if limit < 1:
        raise ValueError("SASTRA_MAX_PDF_BYTES must be a positive integer")
    return limit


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

    limit = configured_max_pdf_bytes()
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
