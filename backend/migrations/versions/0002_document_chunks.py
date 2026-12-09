"""Add keyword-searchable page chunks.

Documents uploaded before this revision have no chunks until
`python -m app.indexing` rebuilds them from their stored pages.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_document_chunks"
down_revision = "0001_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_chunks",
        sa.Column("document_id", sa.Uuid(), primary_key=True),
        sa.Column("page_number", sa.Integer(), primary_key=True),
        sa.Column("chunk_index", sa.Integer(), primary_key=True),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("terms", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("term_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id", "page_number"],
            ["document_pages.document_id", "document_pages.page_number"],
            ondelete="CASCADE",
            name="chunks_page_fkey",
        ),
        sa.CheckConstraint("chunk_index >= 0", name="chunks_nonnegative_index"),
        sa.CheckConstraint(
            "char_start >= 0 AND char_end > char_start", name="chunks_valid_span"
        ),
        sa.CheckConstraint("term_count >= 0", name="chunks_nonnegative_term_count"),
    )
    op.create_index(
        "ix_document_chunks_terms",
        "document_chunks",
        ["terms"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_terms", table_name="document_chunks")
    op.drop_table("document_chunks")
