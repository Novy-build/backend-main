"""Isolate editor runtime-preview app data from published records.

Revision ID: 0012_runtime_preview_data
Revises: 0011_generated_app_rag
Create Date: 2026-11-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_runtime_preview_data"
down_revision: str | None = "0011_generated_app_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_records",
        sa.Column(
            "scope",
            sa.String(length=16),
            nullable=False,
            server_default="live",
        ),
    )
    op.create_index(
        "ix_data_records_scope",
        "data_records",
        ["project_id", "collection_id", "scope"],
    )
    op.add_column(
        "app_versions",
        sa.Column(
            "data_scope",
            sa.String(length=16),
            nullable=False,
            server_default="live",
        ),
    )


def downgrade() -> None:
    op.drop_column("app_versions", "data_scope")
    op.drop_index("ix_data_records_scope", table_name="data_records")
    op.drop_column("data_records", "scope")
