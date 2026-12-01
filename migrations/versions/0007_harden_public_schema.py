"""Protect backend-owned tables from the Supabase Data API.

Revision ID: 0007_harden_public_schema
Revises: 0006_deployments
Create Date: 2026-11-14
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0007_harden_public_schema"
down_revision: str | None = "0006_deployments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BACKEND_TABLES = (
    "profiles",
    "projects",
    "project_databases",
    "data_collections",
    "data_records",
    "app_versions",
    "deployment_targets",
    "deployments",
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    for table in _BACKEND_TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL ON TABLE public."{table}" FROM anon, authenticated')

    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated"
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated"
    )
    for table in _BACKEND_TABLES:
        op.execute(f'GRANT ALL ON TABLE public."{table}" TO anon, authenticated')
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
