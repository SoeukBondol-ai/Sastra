import logging
import os
import unicodedata
from typing import BinaryIO

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import Message

DEFAULT_MAX_PDF_BYTES = 10 * 1024 * 1024
MULTIPART_OVERHEAD_BYTES = 64 * 1024

# Parser diagnostics can contain tokens copied from an untrusted PDF.
pdf_logger = logging.getLogger("pypdf")
pdf_logger.addHandler(logging.NullHandler())
pdf_logger.propagate = False

router = APIRouter(prefix="/api/documents", tags=["documents"])


class DocumentPreview(BaseModel):
    filename: str
    size_bytes: int
    page_count: int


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


def count_pdf_pages(file: BinaryIO) -> int:
    if file.read(5) != b"%PDF-":
        raise HTTPException(422, "The uploaded file has no valid PDF signature.")
    file.seek(0)

    try:
        with PdfReader(file, strict=True) as pdf:
            if pdf.is_encrypted:
                raise HTTPException(422, "Encrypted PDFs are not supported.")
            page_count = len(pdf.pages)
    except (PyPdfError, ValueError, KeyError, TypeError, IndexError, RecursionError):
        raise HTTPException(422, "The uploaded PDF could not be read.") from None

    if page_count == 0:
        raise HTTPException(422, "The uploaded PDF has no pages.")
    return page_count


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
async def upload_pdf(request: Request) -> DocumentPreview:
    """Validate one PDF and return metadata without storing the document."""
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

        page_count = await run_in_threadpool(count_pdf_pages, upload.file)
        return DocumentPreview(
            filename=display_filename(upload.filename or ""),
            size_bytes=upload.size,
            page_count=page_count,
        )
