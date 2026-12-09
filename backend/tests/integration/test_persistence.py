from dataclasses import replace
from datetime import datetime
from io import BytesIO
from uuid import UUID

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, inspect, select

from app.database import database_sessions
from app.extraction import extract_pdf
from app.storage import SqlDocumentRepository, StorageUnavailable
from app.tables import Base, DocumentRow, PageRow

pytestmark = pytest.mark.integration


def test_migration_matches_tables_and_can_be_reapplied(pg_engine, alembic_config):
    with pg_engine.begin() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
        config = alembic_config(connection)
        command.downgrade(config, "base")
        assert "documents" not in inspect(connection).get_table_names()
        assert "document_pages" not in inspect(connection).get_table_names()
        command.upgrade(config, "head")
        assert (
            compare_metadata(MigrationContext.configure(connection), Base.metadata)
            == []
        )


@pytest.mark.anyio
async def test_upload_and_pages_survive_application_restart(
    pg_engine, persisted_api, text_pdf, api_client
):
    text = ["English evidence សេចក្តីយោងខ្មែរ", "", "ទំព័រទីបី Third page"]
    pdf = text_pdf(text)
    async with api_client() as client:
        assert (await client.get("/api/v1/documents")).json() == []
        response = await client.post(
            "/api/v1/documents",
            files={"file": ("../../private/ឯកសារ.pdf", pdf, "application/pdf")},
        )
    assert response.status_code == 200
    result = response.json()
    document_id = UUID(result["document_id"])
    assert result["filename"] == "ឯកសារ.pdf"
    assert result["status"] == "extraction_limited"
    assert result["warning_count"] == 1
    assert datetime.fromisoformat(result["created_at"]).tzinfo is not None

    # A new app and connection pool read the committed data from PostgreSQL.
    async with api_client() as restarted:
        listing = await restarted.get("/api/v1/documents")
    assert listing.status_code == 200
    assert listing.json() == [
        {key: value for key, value in result.items() if key != "pages"}
    ]
    assert "pages" not in listing.json()[0]
    with database_sessions(pg_engine)() as session:
        pages = session.scalars(
            select(PageRow)
            .where(PageRow.document_id == document_id)
            .order_by(PageRow.page_number)
        ).all()
        assert [page.text for page in pages] == text
        assert [page.page_number for page in pages] == [1, 2, 3]
        assert [page.warning for page in pages] == [None, "no_extractable_text", None]
        assert all(page.document_id == document_id for page in pages)


def test_page_insert_failure_rolls_back_document_and_pages(pg_engine, text_pdf):
    repository = SqlDocumentRepository(database_sessions(pg_engine))
    document = extract_pdf(BytesIO(text_pdf(["First", "Second"])))
    # A real unique-key violation occurs after inserting the parent document.
    duplicate_page = replace(document.pages[1], page_number=1)
    invalid = replace(document, pages=(document.pages[0], duplicate_page))

    with pytest.raises(StorageUnavailable):
        repository.save(invalid, "paper.pdf", 1234)

    with database_sessions(pg_engine)() as session:
        assert session.scalar(select(func.count()).select_from(DocumentRow)) == 0
        assert session.scalar(select(func.count()).select_from(PageRow)) == 0
    # The repository remains usable after the failed transaction.
    repository.save(document, "paper.pdf", 1234)
    assert len(repository.list_documents(20, 0)) == 1


@pytest.mark.anyio
async def test_listing_is_paginated_newest_first(persisted_api, text_pdf, api_client):
    async with api_client() as client:
        documents = []
        for name in ["first.pdf", "second.pdf", "third.pdf"]:
            response = await client.post(
                "/api/v1/documents",
                files={"file": (name, text_pdf([name]), "application/pdf")},
            )
            assert response.status_code == 200
            documents.append(response.json())
        result = (await client.get("/api/v1/documents?limit=1&offset=1")).json()
        assert [document["filename"] for document in result] == ["second.pdf"]
        assert (await client.get("/api/v1/documents?offset=3")).json() == []
        newest = (await client.get("/api/v1/documents")).json()
        assert [row["document_id"] for row in newest] == [
            doc["document_id"] for doc in reversed(documents)
        ]
        assert all(row["status"] == "ready" for row in newest)


@pytest.mark.anyio
async def test_storage_schema_failure_is_safe_and_upload_is_atomic(
    pg_engine, persisted_api, text_pdf, caplog, capsys, api_client
):
    with pg_engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE document_pages")
    marker = "PRIVATE_DOCUMENT_CONTENT_42"
    async with api_client() as client:
        response = await client.post(
            "/api/v1/documents",
            files={"file": ("paper.pdf", text_pdf([marker]), "application/pdf")},
        )
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Document storage is unavailable. Try again later."
    }
    assert marker not in response.text + caplog.text
    output = capsys.readouterr()
    assert marker not in output.out + output.err
    with database_sessions(pg_engine)() as session:
        assert session.scalar(select(func.count()).select_from(DocumentRow)) == 0
