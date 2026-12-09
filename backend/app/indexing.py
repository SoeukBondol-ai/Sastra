"""Rebuild keyword chunks from stored page text.

Run after `alembic upgrade head` when documents were uploaded before
document chunks existed, or after changing chunking or tokenization:

    uv run --env-file .env --locked python -m app.indexing
"""

from app.database import create_database_engine, database_sessions
from app.settings import database_url
from app.storage import SqlDocumentRepository


def main() -> None:
    url = database_url()
    if url is None:
        raise SystemExit("Set SASTRA_DATABASE_URL before rebuilding the index.")
    engine = create_database_engine(url)
    try:
        count = SqlDocumentRepository(database_sessions(engine)).rebuild_chunks()
    finally:
        engine.dispose()
    print(f"Rebuilt {count} chunks.")


if __name__ == "__main__":
    main()
