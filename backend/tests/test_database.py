import pytest

from app.database import database_url


@pytest.mark.anyio
async def test_liveness_does_not_require_database_configuration(
    monkeypatch, api_client
):
    monkeypatch.delenv("SASTRA_DATABASE_URL", raising=False)
    async with api_client() as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/api/v1/documents")).status_code == 503


@pytest.mark.anyio
async def test_database_outage_does_not_break_liveness(monkeypatch, api_client):
    monkeypatch.setenv(
        "SASTRA_DATABASE_URL",
        "postgresql+psycopg://test:private@127.0.0.1:1/sastra_test",
    )
    async with api_client() as client:
        assert (await client.get("/health")).status_code == 200
        response = await client.get("/api/v1/documents")
        assert response.status_code == 503
        assert response.json() == {
            "detail": "Document storage is unavailable. Try again later."
        }


@pytest.mark.parametrize(
    "value", ["sqlite:///local.db", "not a url", "mysql://user:private@host/db"]
)
def test_database_config_error_does_not_disclose_url(monkeypatch, value):
    monkeypatch.setenv("SASTRA_DATABASE_URL", value)
    with pytest.raises(ValueError) as error:
        database_url()
    assert str(error.value) == "SASTRA_DATABASE_URL must be a PostgreSQL URL."


def test_database_url_uses_psycopg(monkeypatch):
    monkeypatch.setenv("SASTRA_DATABASE_URL", "postgresql://localhost/sastra")
    assert database_url().drivername == "postgresql+psycopg"
