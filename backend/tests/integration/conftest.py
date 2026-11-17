"""Migrate and clean only a unique schema in an explicitly named test database."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[2]


def make_migration_config(connection):
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["connection"] = connection
    return config


@pytest.fixture
def alembic_config():
    return make_migration_config


@pytest.fixture
def pg_engine():
    value = os.environ.get("SASTRA_TEST_DATABASE_URL")
    if not value:
        pytest.skip("Set SASTRA_TEST_DATABASE_URL to run PostgreSQL integration tests")
    url = make_url(value)
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith(
        "_test"
    ):
        pytest.fail("Use a dedicated PostgreSQL database whose name ends in _test")
    url = url.set(drivername="postgresql+psycopg")
    schema = "sastra_test_" + uuid4().hex
    admin = create_engine(url, hide_parameters=True)
    engine = create_engine(
        url.update_query_dict({"options": f"-csearch_path={schema}"}),
        hide_parameters=True,
    )
    try:
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        with engine.begin() as connection:
            command.upgrade(make_migration_config(connection), "head")
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.dispose()


@pytest.fixture
def persisted_api(pg_engine, monkeypatch):
    # Exercise real application startup and its own pool, not a dependency override.
    monkeypatch.setenv(
        "SASTRA_DATABASE_URL", pg_engine.url.render_as_string(hide_password=False)
    )
