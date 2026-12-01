"""Expand encrypted experimental vision provider references.

Revision ID: 0010_experimental_vision_reference
Revises: 0009_runtime_vision
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_experimental_vision_reference"
down_revision: str | None = "0009_runtime_vision"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Alembic creates version_num as VARCHAR(32) by default, but this revision ID
    # is longer. Widen it before Alembic records this migration. Keep the wider
    # internal column on downgrade because the row still contains this revision
    # until Alembic updates it after downgrade() returns.
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column(
            "alembic_version",
            "version_num",
            existing_type=sa.String(length=32),
            type_=sa.String(length=128),
            existing_nullable=False,
        )
    with op.batch_alter_table("biometric_credentials") as batch_op:
        batch_op.alter_column(
            "provider_reference",
            existing_type=sa.String(length=500),
            type_=sa.Text(),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("biometric_credentials") as batch_op:
        batch_op.alter_column(
            "provider_reference",
            existing_type=sa.Text(),
            type_=sa.String(length=500),
            existing_nullable=False,
        )
