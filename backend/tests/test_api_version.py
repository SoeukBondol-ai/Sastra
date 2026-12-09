import pytest
from httpx import ASGITransport, AsyncClient

from app.database import get_document_repository
from app.main import create_app
from app.settings import cors_origins


@pytest.mark.anyio
async def test_v1_contract_and_legacy_clients_share_storage(
    memory_repository, text_pdf
):
    app = create_app()
    app.dependency_overrides[get_document_repository] = lambda: memory_repository
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/documents",
            files={"file": ("paper.pdf", text_pdf(["Evidence"]), "application/pdf")},
        )
        assert response.status_code == 200
        legacy = await client.get("/api/documents")
        canonical = await client.get("/api/v1/documents")
        assert legacy.json() == canonical.json()
        assert canonical.json()[0]["document_id"] == response.json()["document_id"]
        old_upload = await client.post(
            "/api/documents",
            files={"file": ("old.pdf", text_pdf(["Old client"]), "application/pdf")},
        )
        assert old_upload.status_code == 200
        assert len((await client.get("/api/v1/documents")).json()) == 2
        schema = (await client.get("/openapi.json")).json()
        assert schema["info"]["version"] == "1.0.0"
        assert "/api/v1/documents" in schema["paths"]
        assert "/api/documents" not in schema["paths"]
        assert (await client.get("/health")).status_code == 200


@pytest.mark.anyio
async def test_cors_preflight_accepts_configured_origin_only(monkeypatch):
    monkeypatch.setenv("SASTRA_CORS_ORIGINS", "https://research.example")
    async with AsyncClient(
        transport=ASGITransport(create_app()), base_url="http://test"
    ) as client:
        for origin, status in [
            ("https://research.example", 200),
            ("https://other.example", 400),
        ]:
            response = await client.options(
                "/api/v1/documents",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type",
                },
            )
            assert response.status_code == status
            if status == 200:
                assert response.headers["access-control-allow-origin"] == origin
                assert "access-control-allow-credentials" not in response.headers
            else:
                assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "null",
        "https://example.test/path",
        "https://name:password@example.test",
        "http://localhost:bad",
    ],
)
def test_invalid_cors_origins_are_rejected(monkeypatch, origin):
    monkeypatch.setenv("SASTRA_CORS_ORIGINS", origin)
    with pytest.raises(ValueError, match="HTTP"):
        cors_origins()


def test_empty_cors_setting_disables_browser_origins(monkeypatch):
    monkeypatch.setenv("SASTRA_CORS_ORIGINS", "")
    assert cors_origins() == ()
