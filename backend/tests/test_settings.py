import pytest

from app.main import create_app
from app.settings import DEFAULT_MAX_PDF_BYTES, max_pdf_bytes


def test_size_limit_defaults_to_ten_mebibytes(monkeypatch):
    monkeypatch.delenv("SASTRA_MAX_PDF_BYTES", raising=False)
    assert max_pdf_bytes() == DEFAULT_MAX_PDF_BYTES == 10 * 1024 * 1024


def test_size_limit_is_configurable(monkeypatch):
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", "1234")
    assert max_pdf_bytes() == 1234


@pytest.mark.parametrize("value", ["0", "-1", "ten", "", "1.5"])
def test_invalid_size_limit_is_rejected(monkeypatch, value):
    monkeypatch.setenv("SASTRA_MAX_PDF_BYTES", value)
    with pytest.raises(ValueError, match="positive integer"):
        max_pdf_bytes()


@pytest.mark.parametrize(
    "name,value",
    [
        ("SASTRA_MAX_PDF_BYTES", "ten"),
        ("SASTRA_DATABASE_URL", "sqlite:///private.db"),
        ("SASTRA_CORS_ORIGINS", "*"),
    ],
)
def test_invalid_configuration_fails_before_serving(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name) as error:
        create_app()
    assert value not in str(error.value)
