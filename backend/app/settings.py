"""Environment configuration, validated once when the application is created.

Error messages name the variable but never echo its value, which may hold
credentials.
"""

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DEFAULT_FRONTEND_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"
DEFAULT_MAX_PDF_BYTES = 10 * 1024 * 1024


ANSWER_GENERATORS = ("extractive", "openai_compatible")


@dataclass(frozen=True)
class LlmSettings:
    """An OpenAI-compatible chat server, such as vLLM."""

    base_url: str
    model: str
    api_key: str | None = field(default=None, repr=False)
    timeout_seconds: float = 60.0
    max_tokens: int = 512


@dataclass(frozen=True)
class Settings:
    database_url: URL | None
    cors_origins: tuple[str, ...]
    max_pdf_bytes: int
    answer_generator: str = "extractive"
    llm: LlmSettings | None = None


def load_settings() -> Settings:
    return Settings(
        database_url=database_url(),
        cors_origins=cors_origins(),
        max_pdf_bytes=max_pdf_bytes(),
        answer_generator=answer_generator(),
        llm=llm_settings(),
    )


def database_url() -> URL | None:
    """Return a psycopg URL, or None when document storage is not configured."""
    value = os.environ.get("SASTRA_DATABASE_URL")
    if not value:
        return None
    try:
        url = make_url(value)
    except ArgumentError:
        url = None
    if url is None or url.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("SASTRA_DATABASE_URL must be a PostgreSQL URL.")
    return url.set(drivername="postgresql+psycopg")


def cors_origins() -> tuple[str, ...]:
    """Explicit browser origins for the separate frontend application."""
    value = os.environ.get("SASTRA_CORS_ORIGINS", DEFAULT_FRONTEND_ORIGINS)
    origins = tuple(
        dict.fromkeys(origin.strip() for origin in value.split(",") if origin.strip())
    )
    for origin in origins:
        if not is_http_origin(origin):
            raise ValueError("SASTRA_CORS_ORIGINS must contain HTTP(S) origins only.")
    return origins


def is_http_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        return (
            parsed.scheme in {"http", "https"}
            and parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
            and parsed.port != 0
            and "*" not in origin
        )
    except ValueError:
        return False


def max_pdf_bytes() -> int:
    value = os.environ.get("SASTRA_MAX_PDF_BYTES")
    if value is None:
        return DEFAULT_MAX_PDF_BYTES
    try:
        limit = int(value)
    except ValueError:
        limit = 0
    if limit < 1:
        raise ValueError("SASTRA_MAX_PDF_BYTES must be a positive integer.")
    return limit


def answer_generator() -> str:
    value = os.environ.get("SASTRA_ANSWER_GENERATOR", "extractive").strip().lower()
    if value not in ANSWER_GENERATORS:
        raise ValueError(
            "SASTRA_ANSWER_GENERATOR must be one of: " + ", ".join(ANSWER_GENERATORS)
        )
    if value == "openai_compatible" and llm_settings() is None:
        raise ValueError(
            "SASTRA_ANSWER_GENERATOR=openai_compatible needs SASTRA_LLM_BASE_URL "
            "and SASTRA_LLM_MODEL."
        )
    return value


def llm_settings() -> LlmSettings | None:
    base_url = os.environ.get("SASTRA_LLM_BASE_URL", "").strip()
    model = os.environ.get("SASTRA_LLM_MODEL", "").strip()
    if not base_url and not model:
        return None
    if not model:
        raise ValueError("SASTRA_LLM_MODEL is required with SASTRA_LLM_BASE_URL.")
    try:
        parsed = urlsplit(base_url)
        valid = (
            parsed.scheme in {"http", "https"}
            and parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            "SASTRA_LLM_BASE_URL must be an HTTP(S) URL without credentials."
        )
    try:
        timeout = float(os.environ.get("SASTRA_LLM_TIMEOUT_SECONDS", "60"))
    except ValueError:
        timeout = 0
    if not 0 < timeout <= 600:
        raise ValueError("SASTRA_LLM_TIMEOUT_SECONDS must be between 0 and 600.")
    return LlmSettings(
        base_url=base_url.rstrip("/"),
        model=model,
        api_key=os.environ.get("SASTRA_LLM_API_KEY") or None,
        timeout_seconds=timeout,
    )
