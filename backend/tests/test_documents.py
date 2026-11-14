import asyncio
from io import BytesIO

import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PdfWriter

from app.documents import (
    MULTIPART_OVERHEAD_BYTES,
    configured_max_pdf_bytes,
    display_filename,
)
from app.main import app

upload_url = "/api/documents"


def make_pdf(pages=2, *, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=300)
    if encrypted:
        writer.encrypt("fixture-password")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def post_upload(**kwargs):
    async def request():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post(upload_url, **kwargs)

    return asyncio.run(request())


def upload(data, name="sample.pdf", media_type="application/pdf"):
    return post_upload(files={"file": (name, data, media_type)})


def test_pdf_upload_returns_metadata(monkeypatch):
    pdf = make_pdf()
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", str(len(pdf)))

    response = upload(pdf, "../../private/ឯកសារ.pdf")

    assert response.status_code == 200
    assert response.json() == {
        "filename": "ឯកសារ.pdf",
        "size_bytes": len(pdf),
        "page_count": 2,
    }


@pytest.mark.parametrize(
    "name,expected",
    [
        (r"C:\private\paper.pdf", "paper.pdf"),
        ("paper\x00\u202e.pdf", "paper.pdf"),
        ("../..", "document.pdf"),
    ],
)
def test_filename_is_display_only(name, expected):
    assert display_filename(name) == expected


@pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.7\nnot a document"])
def test_empty_and_invalid_pdfs_are_rejected(data):
    assert upload(data).status_code == 422


def test_encrypted_pdf_is_rejected():
    assert upload(make_pdf(encrypted=True)).status_code == 422


def test_pdf_without_pages_is_rejected():
    assert upload(make_pdf(pages=0)).status_code == 422


def test_wrong_content_types_are_rejected():
    assert upload(make_pdf(), media_type="text/plain").status_code == 415
    assert post_upload(json={"file": "sample.pdf"}).status_code == 415


def test_missing_or_multiple_files_are_rejected():
    file = ("sample.pdf", make_pdf(), "application/pdf")
    assert post_upload(files={"other": file}).status_code == 422
    response = post_upload(files=[("file", file), ("file", file)])
    assert response.status_code == 400


def test_file_one_byte_over_limit_is_rejected(monkeypatch):
    pdf = make_pdf()
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", str(len(pdf) - 1))

    assert upload(pdf).status_code == 413


def test_stream_is_bounded_without_content_length(monkeypatch):
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", "1024")

    async def body():
        yield (
            b'--pdf\r\nContent-Disposition: form-data; name="file"; '
            b'filename="sample.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
        )
        yield b"x" * (1024 + MULTIPART_OVERHEAD_BYTES)
        pytest.fail("The server should stop reading once the request limit is reached")

    response = post_upload(
        headers={"Content-Type": "multipart/form-data; boundary=pdf"},
        content=body(),
    )

    assert "content-length" not in response.request.headers
    assert response.status_code == 413


def test_invalid_pdf_content_is_not_disclosed(caplog, capsys):
    marker = "PRIVATE_DOCUMENT_CONTENT_42"

    response = upload(f"%PDF-1.7\n{marker}\n%%EOF".encode())

    assert response.status_code == 422
    assert marker not in response.text
    assert marker not in caplog.text
    output = capsys.readouterr()
    assert marker not in output.out + output.err


def test_size_limit_is_configurable(monkeypatch):
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", "1234")
    assert configured_max_pdf_bytes() == 1234
