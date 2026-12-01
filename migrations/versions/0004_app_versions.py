"""Create immutable generated-application versions.

Revision ID: 0004_app_versions
Revises: 0003_app_data
Create Date: 2026-11-11
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0004_app_versions"
down_revision: str | None = "0003_app_data"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "app_versions",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.String(length=200), nullable=False),
        sa.Column("manifest", json_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_app_versions_owner_id", "app_versions", ["owner_id"])
    op.create_index("ix_app_versions_project_id", "app_versions", ["project_id"])
    op.create_index(
        "ix_app_versions_owner_project",
        "app_versions",
        ["owner_id", "project_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_app_versions_owner_project", table_name="app_versions")
    op.drop_index("ix_app_versions_project_id", table_name="app_versions")
    op.drop_index("ix_app_versions_owner_id", table_name="app_versions")
    op.drop_table("app_versions")
