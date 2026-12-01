from __future__ import annotations

import importlib
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_long_revision_widens_postgresql_alembic_version_column() -> None:
    migration = importlib.import_module("migrations.versions.0010_experimental_vision_reference")
    operation = MagicMock()
    operation.get_bind.return_value = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    migration.op = operation

    migration.upgrade()

    operation.alter_column.assert_called_once()
    call = operation.alter_column.call_args
    assert call.args == ("alembic_version", "version_num")
    assert call.kwargs["existing_type"].length == 32
    assert call.kwargs["type_"].length == 128


def test_alembic_upgrade_head_on_empty_database(tmp_path: Path) -> None:
    database_path = tmp_path / "migration-test.db"
    environment = os.environ.copy()
    environment.update(
        {
            "NOVY_ENVIRONMENT": "test",
            "NOVY_DATABASE_URL": f"sqlite+aiosqlite:///{database_path.as_posix()}",
            "NOVY_CORS_ORIGINS": '["http://localhost:5173"]',
        }
    )
    environment.pop("NOVY_COOKIE_SECURE", None)

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=REPOSITORY_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert database_path.exists()

    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        columns = {row[1] for row in connection.execute("PRAGMA table_info(profiles)").fetchall()}
        project_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(projects)").fetchall()
        }
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        credential_columns = {
            row[1]: row[2]
            for row in connection.execute("PRAGMA table_info(biometric_credentials)").fetchall()
        }
        record_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(data_records)").fetchall()
        }
        app_version_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(app_versions)").fetchall()
        }

    assert {"profiles", "alembic_version"} <= tables
    assert {
        "projects",
        "project_databases",
        "data_collections",
        "data_records",
        "app_versions",
        "deployment_targets",
        "deployments",
        "assistant_knowledge_sources",
        "assistant_knowledge_chunks",
        "runtime_users",
        "runtime_login_codes",
        "runtime_sessions",
        "vision_challenges",
        "biometric_credentials",
        "biometric_consents",
        "rag_file_sources",
        "rag_documents",
        "rag_chunks",
        "rag_messages",
        "runtime_action_executions",
    } <= tables
    assert {
        "user_id",
        "display_name",
        "email",
        "status",
        "created_at",
        "updated_at",
    } <= columns
    assert {
        "id",
        "owner_id",
        "name",
        "project_type",
        "schema_version",
        "document",
        "revision",
        "created_at",
        "updated_at",
        "deleted_at",
        "imported_at",
    } <= project_columns
    assert credential_columns["provider_reference"] == "TEXT"
    assert "scope" in record_columns
    assert "data_scope" in app_version_columns
    assert revision == ("0012_runtime_preview_data",)
