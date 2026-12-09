"""Configure PostgreSQL lazily; API liveness does not connect to the database."""

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from app.storage import DocumentRepository, SqlDocumentRepository, StorageUnavailable


def create_database_engine(url: URL) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


def database_sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def get_document_repository(request: Request) -> DocumentRepository:
    sessions = getattr(request.app.state, "database_sessions", None)
    if sessions is None:
        raise StorageUnavailable
    return SqlDocumentRepository(sessions)
