"""Configure PostgreSQL lazily; API liveness does not connect to the database."""

import os

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from app.storage import DocumentRepository, SqlDocumentRepository, StorageUnavailable


def database_url() -> URL | None:
    value = os.environ.get("SASTRA_DATABASE_URL")
    if not value:
        return None
    try:
        url = make_url(value)
        if url.drivername not in {"postgresql", "postgresql+psycopg"}:
            raise ValueError
        return url.set(drivername="postgresql+psycopg")
    except (ArgumentError, ValueError):
        raise ValueError("SASTRA_DATABASE_URL must be a PostgreSQL URL.") from None


def create_database_engine(url: URL) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


def get_document_repository(request: Request) -> DocumentRepository:
    sessions = getattr(request.app.state, "database_sessions", None)
    if sessions is None:
        raise StorageUnavailable
    return SqlDocumentRepository(sessions)


def database_sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
