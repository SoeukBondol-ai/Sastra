"""Environment configuration, validated once when the application is created.

Error messages name the variable but never echo its value, which may hold
credentials.
"""

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DEFAULT_FRONTEND_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"
DEFAULT_MAX_PDF_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    database_url: URL | None
    cors_origins: tuple[str, ...]
    max_pdf_bytes: int


def load_settings() -> Settings:
    return Settings(
        database_url=database_url(),
        cors_origins=cors_origins(),
        max_pdf_bytes=max_pdf_bytes(),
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
