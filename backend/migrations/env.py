"""Apply migrations to the configured PostgreSQL database."""

from alembic import context
from sqlalchemy import Connection

from app.database import create_database_engine, database_url
from app.tables import Base

config = context.config


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    url = database_url()
    if url is None:
        raise RuntimeError("Set SASTRA_DATABASE_URL before running migrations.")
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    run_migrations(config.attributes["connection"])
else:
    url = database_url()
    if url is None:
        raise RuntimeError("Set SASTRA_DATABASE_URL before running migrations.")
    engine = create_database_engine(url)
    try:
        with engine.connect() as connection:
            run_migrations(connection)
    finally:
        engine.dispose()
