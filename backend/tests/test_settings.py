import pytest

from app.main import create_app
from app.settings import DEFAULT_MAX_PDF_BYTES, load_settings, max_pdf_bytes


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


def test_extractive_generator_is_the_default(monkeypatch):
    for name in ["SASTRA_ANSWER_GENERATOR", "SASTRA_LLM_BASE_URL", "SASTRA_LLM_MODEL"]:
        monkeypatch.delenv(name, raising=False)
    settings = load_settings()
    assert settings.answer_generator == "extractive"
    assert settings.llm is None


def test_llm_settings_hide_the_api_key(monkeypatch):
    monkeypatch.setenv("SASTRA_ANSWER_GENERATOR", "openai_compatible")
    monkeypatch.setenv("SASTRA_LLM_BASE_URL", "http://127.0.0.1:8001/v1/")
    monkeypatch.setenv("SASTRA_LLM_MODEL", "local-model")
    monkeypatch.setenv("SASTRA_LLM_API_KEY", "private-key")
    settings = load_settings()

    assert settings.llm.base_url == "http://127.0.0.1:8001/v1"
    assert settings.llm.api_key == "private-key"
    assert "private-key" not in repr(settings)
    assert create_app(settings).state.answer_generator.name == "openai_compatible"


@pytest.mark.parametrize(
    "env,name",
    [
        ({"SASTRA_ANSWER_GENERATOR": "magic"}, "SASTRA_ANSWER_GENERATOR"),
        ({"SASTRA_ANSWER_GENERATOR": "openai_compatible"}, "SASTRA_ANSWER_GENERATOR"),
        ({"SASTRA_LLM_BASE_URL": "http://llm.test"}, "SASTRA_LLM_MODEL"),
        (
            {"SASTRA_LLM_BASE_URL": "http://u:p@llm.test", "SASTRA_LLM_MODEL": "m"},
            "SASTRA_LLM_BASE_URL",
        ),
        (
            {
                "SASTRA_LLM_BASE_URL": "http://llm.test",
                "SASTRA_LLM_MODEL": "m",
                "SASTRA_LLM_TIMEOUT_SECONDS": "nan",
            },
            "SASTRA_LLM_TIMEOUT_SECONDS",
        ),
    ],
)
def test_invalid_generator_settings_fail_startup(monkeypatch, env, name):
    for variable in [
        "SASTRA_ANSWER_GENERATOR",
        "SASTRA_LLM_BASE_URL",
        "SASTRA_LLM_MODEL",
        "SASTRA_LLM_TIMEOUT_SECONDS",
    ]:
        monkeypatch.delenv(variable, raising=False)
    for variable, value in env.items():
        monkeypatch.setenv(variable, value)
    with pytest.raises(ValueError, match=name):
        load_settings()
