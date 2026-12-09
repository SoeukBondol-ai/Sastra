import asyncio
from dataclasses import replace
from io import BytesIO
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PageObject, PdfWriter
from pypdf.errors import PdfReadError

from app.database import get_document_repository
from app.documents import MULTIPART_OVERHEAD_BYTES, display_filename
from app.main import create_app
from app.settings import load_settings
from app.storage import StorageUnavailable

DOCUMENTS_URL = "/api/v1/documents"


class DocumentsApi:
    """Synchronous helpers for one app instance backed by the memory repository."""

    def __init__(self, app):
        self.app = app

    def request(self, method, **kwargs):
        async def send():
            async with AsyncClient(
                transport=ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                return await client.request(method, DOCUMENTS_URL, **kwargs)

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


def make_pdf(pages=2, *, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=300)
    if encrypted:
        writer.encrypt("fixture-password")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_pdf_upload_returns_metadata(make_api):
    pdf = make_pdf()
    api = make_api(max_pdf_bytes=len(pdf))

    response = api.upload(pdf, "../../private/ឯកសារ.pdf")

    assert response.status_code == 200
    result = response.json()
    assert UUID(result["document_id"]).version == 4
    assert result == {
        "document_id": result["document_id"],
        "filename": "ឯកសារ.pdf",
        "size_bytes": len(pdf),
        "page_count": 2,
        "created_at": result["created_at"],
        "status": "extraction_limited",
        "warning_count": 2,
        "pages": [
            {
                "document_id": result["document_id"],
                "page_number": page_number,
                "text": "",
                "warning": "no_extractable_text",
            }
            for page_number in (1, 2)
        ],
    }


@pytest.mark.parametrize(
    "pages",
    [
        ["Evidence from an English document."],
        ["សាស្ត្រ ជាឯកសារស្រាវជ្រាវ ភាសាខ្មែរ"],
        ["English evidence សេចក្តីយោងខ្មែរ", "ទំព័រទីពីរ Second page"],
    ],
)
def test_upload_preserves_text_and_page_references(api, text_pdf, pages):
    response = api.upload(text_pdf(pages))

    assert response.status_code == 200
    result = response.json()
    assert UUID(result["document_id"]).version == 4
    assert result["page_count"] == len(pages)
    assert result["status"] == "ready"
    assert result["warning_count"] == 0
    assert result["pages"] == [
        {
            "document_id": result["document_id"],
            "page_number": page_number,
            "text": text,
            "warning": None,
        }
        for page_number, text in enumerate(pages, start=1)
    ]


def test_empty_page_keeps_its_reference_between_text_pages(api, text_pdf):
    pages = ["First page", "", "ទំព័រទីបី Third page"]

    result = api.upload(text_pdf(pages)).json()

    assert result["page_count"] == 3
    assert [page["page_number"] for page in result["pages"]] == [1, 2, 3]
    assert [page["text"] for page in result["pages"]] == pages
    assert [page["warning"] for page in result["pages"]] == [
        None,
        "no_extractable_text",
        None,
    ]


def test_whitespace_only_page_is_extraction_limited(api, text_pdf):
    result = api.upload(text_pdf(["   "])).json()

    assert result["pages"][0]["text"] == "   "
    assert result["pages"][0]["warning"] == "no_extractable_text"


def test_image_only_page_is_extraction_limited(api, image_pdf):
    response = api.upload(image_pdf)

    assert response.status_code == 200
    assert response.json()["pages"][0]["text"] == ""
    assert response.json()["pages"][0]["warning"] == "no_extractable_text"


def test_each_upload_gets_an_independent_document_reference(api, text_pdf):
    pdf = text_pdf(["Same source"])
    first = api.upload(pdf).json()
    second = api.upload(pdf).json()

    assert first["document_id"] != second["document_id"]
    for result in (first, second):
        assert result["pages"][0]["document_id"] == result["document_id"]


def test_document_list_starts_empty(api):
    response = api.list_documents()
    assert response.status_code == 200
    assert response.json() == []


def test_document_listing_has_safe_metadata_only(api, text_pdf):
    result = api.upload(
        text_pdf(["PRIVATE PAGE TEXT"]), "../../private/paper.pdf"
    ).json()

    response = api.list_documents()

    assert response.status_code == 200
    assert response.json() == [
        {key: value for key, value in result.items() if key != "pages"}
    ]
    assert "PRIVATE PAGE TEXT" not in response.text
    assert "private/" not in response.text


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_document_listing_rejects_invalid_pagination(api, params):
    assert api.list_documents(params=params).status_code == 422


def test_storage_failure_is_safe(api, memory_repository, monkeypatch):
    def fail(*args):
        raise StorageUnavailable("PRIVATE DATABASE DETAILS")

    monkeypatch.setattr(memory_repository, "save", fail)
    response = api.upload(make_pdf())
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Document storage is unavailable. Try again later."
    }


def test_storage_not_configured_returns_503(make_api):
    api = make_api(repository=None)
    assert api.list_documents().status_code == 503


def test_page_extraction_failure_is_safe_and_other_pages_survive(
    api, text_pdf, monkeypatch, caplog, capsys
):
    original_extract_text = PageObject.extract_text
    calls = 0
    marker = "PRIVATE_PAGE_CONTENT_42"

    def fail_second_page(page):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PdfReadError(marker)
        return original_extract_text(page)

    monkeypatch.setattr(PageObject, "extract_text", fail_second_page)

    response = api.upload(text_pdf(["First", marker, "Third"]))

    assert response.status_code == 200
    result = response.json()
    assert result["page_count"] == 3
    assert [page["page_number"] for page in result["pages"]] == [1, 2, 3]
    assert [page["text"] for page in result["pages"]] == ["First", "", "Third"]
    assert result["pages"][1]["warning"] == "text_extraction_failed"
    assert marker not in response.text
    assert marker not in caplog.text
    output = capsys.readouterr()
    assert marker not in output.out + output.err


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
def test_empty_and_invalid_pdfs_are_rejected(api, data):
    assert api.upload(data).status_code == 422


def test_encrypted_pdf_is_rejected(api):
    assert api.upload(make_pdf(encrypted=True)).status_code == 422


def test_pdf_without_pages_is_rejected(api):
    assert api.upload(make_pdf(pages=0)).status_code == 422


def test_wrong_content_types_are_rejected(api):
    assert api.upload(make_pdf(), media_type="text/plain").status_code == 415
    assert api.post(json={"file": "sample.pdf"}).status_code == 415


def test_missing_or_multiple_files_are_rejected(api):
    file = ("sample.pdf", make_pdf(), "application/pdf")
    assert api.post(files={"other": file}).status_code == 422
    response = api.post(files=[("file", file), ("file", file)])
    assert response.status_code == 400


def test_file_one_byte_over_limit_is_rejected(make_api):
    pdf = make_pdf()
    api = make_api(max_pdf_bytes=len(pdf) - 1)

    assert api.upload(pdf).status_code == 413


def test_stream_is_bounded_without_content_length(make_api):
    api = make_api(max_pdf_bytes=1024)

    async def body():
        yield (
            b'--pdf\r\nContent-Disposition: form-data; name="file"; '
            b'filename="sample.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
        )
        yield b"x" * (1024 + MULTIPART_OVERHEAD_BYTES)
        pytest.fail("The server should stop reading once the request limit is reached")

    response = api.post(
        headers={"Content-Type": "multipart/form-data; boundary=pdf"},
        content=body(),
    )

    assert "content-length" not in response.request.headers
    assert response.status_code == 413


def test_invalid_pdf_content_is_not_disclosed(api, caplog, capsys):
    marker = "PRIVATE_DOCUMENT_CONTENT_42"

    response = api.upload(f"%PDF-1.7\n{marker}\n%%EOF".encode())

    assert response.status_code == 422
    assert marker not in response.text
    assert marker not in caplog.text
    output = capsys.readouterr()
    assert marker not in output.out + output.err
