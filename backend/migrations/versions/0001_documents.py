"""Create document metadata and extracted pages."""

import sqlalchemy as sa
from alembic import op

revision = "0001_documents"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("document_id", sa.Uuid(), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("warning_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("size_bytes > 0", name="documents_positive_size"),
        sa.CheckConstraint("page_count > 0", name="documents_positive_page_count"),
        sa.CheckConstraint(
            "status IN ('ready', 'extraction_limited')", name="documents_valid_status"
        ),
        sa.CheckConstraint(
            "warning_count >= 0 AND warning_count <= page_count",
            name="documents_valid_warning_count",
        ),
    )
    op.create_index(
        "ix_documents_created_at_id", "documents", ["created_at", "document_id"]
    )
    op.create_table(
        "document_pages",
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.document_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("page_number", sa.Integer(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("warning", sa.String(32)),
        sa.CheckConstraint("page_number > 0", name="pages_positive_number"),
        sa.CheckConstraint(
            "warning IS NULL OR warning IN "
            "('no_extractable_text', 'text_extraction_failed')",
            name="pages_valid_warning",
        ),
    )


def downgrade() -> None:
    op.drop_table("document_pages")
    op.drop_index("ix_documents_created_at_id", table_name="documents")
    op.drop_table("documents")
