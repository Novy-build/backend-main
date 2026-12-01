"""Add generated-app identity and biometric metadata.

Revision ID: 0009_runtime_vision
Revises: 0008_assistant_knowledge
Create Date: 2026-11-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_runtime_vision"
down_revision: str | None = "0008_assistant_knowledge"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "runtime_users",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("project_id", "email"),
    )
    op.create_index("ix_runtime_users_project_id", "runtime_users", ["project_id"])
    op.create_table(
        "runtime_login_codes",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("user_id", sa.String(80), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_runtime_login_codes_user_id", "runtime_login_codes", ["user_id"])
    op.create_index("ix_runtime_login_codes_code_hash", "runtime_login_codes", ["code_hash"])
    op.create_table(
        "runtime_sessions",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_runtime_sessions_project_id", "runtime_sessions", ["project_id"])
    op.create_index("ix_runtime_sessions_user_id", "runtime_sessions", ["user_id"])
    op.create_index(
        "ix_runtime_sessions_token_hash", "runtime_sessions", ["token_hash"], unique=True
    )
    op.create_table(
        "vision_challenges",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("app_version_id", sa.String(80), nullable=False),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("action_id", sa.String(200), nullable=False),
        sa.Column("operation", sa.String(24), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["app_version_id"], ["app_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_vision_challenges_app_version_id", "vision_challenges", ["app_version_id"])
    op.create_index("ix_vision_challenges_project_id", "vision_challenges", ["project_id"])
    op.create_index(
        "ix_vision_challenge_action", "vision_challenges", ["app_version_id", "action_id"]
    )
    op.create_table(
        "biometric_credentials",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("provider_reference", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("project_id", "user_id"),
    )
    op.create_index("ix_biometric_credentials_project_id", "biometric_credentials", ["project_id"])
    op.create_index("ix_biometric_credentials_user_id", "biometric_credentials", ["user_id"])
    op.create_table(
        "biometric_consents",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.String(200), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=False),
        sa.Column("policy_version", sa.String(100), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["runtime_users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_biometric_consents_project_id", "biometric_consents", ["project_id"])
    op.create_index("ix_biometric_consents_user_id", "biometric_consents", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        for table in (
            "runtime_users",
            "runtime_login_codes",
            "runtime_sessions",
            "vision_challenges",
            "biometric_credentials",
            "biometric_consents",
        ):
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'REVOKE ALL ON TABLE public."{table}" FROM anon, authenticated')


def downgrade() -> None:
    for table in (
        "biometric_consents",
        "biometric_credentials",
        "vision_challenges",
        "runtime_sessions",
        "runtime_login_codes",
        "runtime_users",
    ):
        op.drop_table(table)
