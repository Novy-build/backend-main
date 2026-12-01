"""Persist the Novy project type.

Revision ID: 0005_project_type
Revises: 0004_app_versions
Create Date: 2026-11-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_project_type"
down_revision: str | None = "0004_app_versions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "project_type",
            sa.String(length=16),
            nullable=False,
            server_default="app",
        ),
    )


def downgrade() -> None:
    op.drop_column("projects", "project_type")
