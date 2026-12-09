"""Apply migrations to the configured PostgreSQL database."""

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.engine import URL

from app.database import create_database_engine
from app.settings import database_url
from app.tables import Base

config = context.config


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


def required_database_url() -> URL:
    url = database_url()
    if url is None:
        raise RuntimeError("Set SASTRA_DATABASE_URL before running migrations.")
    return url


if context.is_offline_mode():
    context.configure(
        url=required_database_url(), target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    run_migrations(config.attributes["connection"])
else:
    engine = create_database_engine(required_database_url())
    try:
        with engine.connect() as connection:
            run_migrations(connection)
    finally:
        engine.dispose()
