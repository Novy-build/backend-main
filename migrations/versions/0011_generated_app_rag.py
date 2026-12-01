"""Add generated-application RAG persistence.

Revision ID: 0011_generated_app_rag
Revises: 0010_experimental_vision_reference
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "0011_generated_app_rag"
down_revision: str | None = "0010_experimental_vision_reference"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = (
    "rag_file_sources",
    "rag_documents",
    "rag_chunks",
    "rag_messages",
    "runtime_action_executions",
)


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    embedding_type = sa.JSON().with_variant(VECTOR(256), "postgresql")

    op.create_table(
        "rag_file_sources",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(100), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_rag_file_sources_owner_id", "rag_file_sources", ["owner_id"])
    op.create_index("ix_rag_file_sources_project_id", "rag_file_sources", ["project_id"])
    op.create_index(
        "ix_rag_file_sources_project_created", "rag_file_sources", ["project_id", "created_at"]
    )

    op.create_table(
        "rag_documents",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("profile_id", sa.String(80), nullable=False),
        sa.Column("index_name", sa.String(200), nullable=False),
        sa.Column("namespace", sa.String(200), nullable=False, server_default=""),
        sa.Column("document_id", sa.String(200), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("metadata_json", json_type, nullable=False),
        sa.Column("app_version_id", sa.String(80), nullable=False),
        sa.Column("action_id", sa.String(200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["app_version_id"], ["app_versions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "project_id",
            "profile_id",
            "index_name",
            "namespace",
            "document_id",
            name="uq_rag_document_scope",
        ),
    )
    op.create_index("ix_rag_documents_project_id", "rag_documents", ["project_id"])
    op.create_index("ix_rag_documents_app_version_id", "rag_documents", ["app_version_id"])
    op.create_index(
        "ix_rag_documents_scope",
        "rag_documents",
        ["project_id", "profile_id", "index_name", "namespace"],
    )

    op.create_table(
        "rag_chunks",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("document_row_id", sa.String(80), nullable=False),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("profile_id", sa.String(80), nullable=False),
        sa.Column("index_name", sa.String(200), nullable=False),
        sa.Column("namespace", sa.String(200), nullable=False, server_default=""),
        sa.Column("document_id", sa.String(200), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("metadata_json", json_type, nullable=False),
        sa.Column("embedding_model", sa.String(200), nullable=False),
        sa.Column("embedding", embedding_type, nullable=False),
        sa.ForeignKeyConstraint(["document_row_id"], ["rag_documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_row_id", "ordinal", name="uq_rag_chunk_document_ordinal"),
    )
    op.create_index("ix_rag_chunks_document_row_id", "rag_chunks", ["document_row_id"])
    op.create_index("ix_rag_chunks_project_id", "rag_chunks", ["project_id"])
    op.create_index(
        "ix_rag_chunks_scope",
        "rag_chunks",
        ["project_id", "profile_id", "index_name", "namespace"],
    )
    if dialect == "postgresql":
        op.execute(
            "CREATE INDEX ix_rag_chunks_embedding_hnsw ON rag_chunks "
            "USING hnsw (embedding vector_cosine_ops)"
        )

    op.create_table(
        "rag_messages",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("app_version_id", sa.String(80), nullable=False),
        sa.Column("scope_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["app_version_id"], ["app_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_rag_messages_project_id", "rag_messages", ["project_id"])
    op.create_index("ix_rag_messages_app_version_id", "rag_messages", ["app_version_id"])
    op.create_index(
        "ix_rag_messages_scope", "rag_messages", ["app_version_id", "scope_hash", "created_at"]
    )

    op.create_table(
        "runtime_action_executions",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("app_version_id", sa.String(80), nullable=False),
        sa.Column("action_id", sa.String(200), nullable=False),
        sa.Column("execution_id", sa.String(200), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("result_json", json_type, nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["app_version_id"], ["app_versions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "app_version_id", "action_id", "execution_id", name="uq_runtime_action_execution"
        ),
    )
    op.create_index(
        "ix_runtime_action_executions_app_version_id",
        "runtime_action_executions",
        ["app_version_id"],
    )

    if dialect == "postgresql":
        for table in _TABLES:
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'REVOKE ALL ON TABLE public."{table}" FROM anon, authenticated')


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    for table in reversed(_TABLES):
        if dialect == "postgresql":
            op.execute(f'GRANT ALL ON TABLE public."{table}" TO anon, authenticated')
            op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
        op.drop_table(table)
