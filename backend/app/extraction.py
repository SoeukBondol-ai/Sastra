"""Read PDF text with source references, without storing uploaded content."""

import logging
from dataclasses import dataclass
from typing import BinaryIO, Literal
from uuid import UUID, uuid4

from pypdf import PageObject, PdfReader
from pypdf.errors import PyPdfError

# Parser diagnostics can contain tokens copied from an untrusted PDF.
pdf_logger = logging.getLogger("pypdf")
pdf_logger.addHandler(logging.NullHandler())
pdf_logger.propagate = False

PDF_READ_ERRORS = (
    PyPdfError,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    RecursionError,
    OverflowError,
    NotImplementedError,
)


PageWarning = Literal["no_extractable_text", "text_extraction_failed"]
DocumentStatus = Literal["ready", "extraction_limited"]


class InvalidPdfError(Exception):
    """A PDF cannot be processed; its message is safe to return to a client."""


@dataclass(frozen=True)
class ExtractedPage:
    document_id: UUID
    page_number: int
    text: str
    warning: PageWarning | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    document_id: UUID
    pages: tuple[ExtractedPage, ...]

    @property
    def warning_count(self) -> int:
        return sum(page.warning is not None for page in self.pages)

    @property
    def status(self) -> DocumentStatus:
        """Any page warning limits the document, even if other pages have text."""
        return "extraction_limited" if self.warning_count else "ready"


def extract_page(
    page: PageObject, document_id: UUID, page_number: int
) -> ExtractedPage:
    """Keep a reference even when an individual page cannot provide text."""
    try:
        text = page.extract_text() or ""
    except PDF_READ_ERRORS:
        return ExtractedPage(document_id, page_number, "", "text_extraction_failed")

    # Preserve Unicode and source whitespace; whitespace alone is not evidence.
    warning = None if text.strip() else "no_extractable_text"
    return ExtractedPage(document_id, page_number, text, warning)


def extract_pdf(file: BinaryIO) -> ExtractedDocument:
    """Validate a PDF and extract each page in order with a per-upload UUID."""
    file.seek(0)
    if file.read(5) != b"%PDF-":
        raise InvalidPdfError("The uploaded file has no valid PDF signature.")
    file.seek(0)

    try:
        with PdfReader(file, strict=True) as pdf:
            if pdf.is_encrypted:
                raise InvalidPdfError("Encrypted PDFs are not supported.")
            if not pdf.pages:
                raise InvalidPdfError("The uploaded PDF has no pages.")

            document_id = uuid4()
            pages = tuple(
                extract_page(page, document_id, page_number)
                for page_number, page in enumerate(pdf.pages, start=1)
            )
    except PDF_READ_ERRORS:
        raise InvalidPdfError("The uploaded PDF could not be read.") from None

    return ExtractedDocument(document_id, pages)
