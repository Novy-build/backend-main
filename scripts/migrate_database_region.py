"""Copy Novy's application data to a new PostgreSQL/Supabase region.

This migrates only Novy's ``public`` application tables. Supabase Auth remains
in the original project, so existing user ids, passwords, and browser sessions
continue to work. Point ``NOVY_DATABASE_URL`` at the target after verification.

Preview the source and verify an empty target:

    python scripts/migrate_database_region.py

Apply migrations and copy the rows:

    python scripts/migrate_database_region.py --execute

Set ``NOVY_MIGRATION_TARGET_DATABASE_URL`` in the ignored ``.env`` file, or
pass ``--target-url`` explicitly. The environment setting avoids putting a
database password in shell history.

The target must be empty. The script never truncates or overwrites rows.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import asyncpg  # type: ignore[import-untyped]

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.infrastructure.config import get_settings  # noqa: E402

TABLES = (
    "profiles",
    "projects",
    "project_databases",
    "data_collections",
    "data_records",
    "app_versions",
    "deployment_targets",
    "deployments",
)


def _driverless(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def _table_count(connection: asyncpg.Connection, table: str) -> int | None:
    exists = await connection.fetchval("select to_regclass($1)", f"public.{table}")
    if exists is None:
        return None
    return int(
        await connection.fetchval(f'SELECT count(*) FROM public."{table}"')  # noqa: S608
    )


async def _counts(connection: asyncpg.Connection) -> dict[str, int | None]:
    return {table: await _table_count(connection, table) for table in TABLES}


def _print_counts(label: str, counts: dict[str, int | None]) -> None:
    print(label)
    for table, count in counts.items():
        value = "not created" if count is None else str(count)
        print(f"  {table:<22} {value:>12}")


def _run_migrations(target_url: str) -> None:
    environment = dict(os.environ)
    environment["NOVY_DATABASE_URL"] = target_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=os.path.dirname(os.path.dirname(__file__)),
        env=environment,
        check=True,
    )


async def _copy_table(
    source: asyncpg.Connection,
    target: asyncpg.Connection,
    table: str,
) -> int:
    columns = await source.fetch(
        """
        select column_name
        from information_schema.columns
        where table_schema = 'public' and table_name = $1
        order by ordinal_position
        """,
        table,
    )
    names = [str(row["column_name"]) for row in columns]
    rows = await source.fetch(f'SELECT * FROM public."{table}"')  # noqa: S608
    if not rows:
        return 0
    records = [tuple(row[name] for name in names) for row in rows]
    await target.copy_records_to_table(
        table,
        schema_name="public",
        columns=names,
        records=records,
    )
    return len(records)


async def migrate(target_url: str, *, execute: bool) -> int:
    source_url = _driverless(get_settings().database_url)
    target_url = _driverless(target_url)
    if source_url == target_url:
        print("Source and target URLs are the same; refusing to continue.")
        return 2

    source = await asyncpg.connect(source_url)
    try:
        source_counts = await _counts(source)
        _print_counts("Source rows:", source_counts)

        if execute:
            print("\nApplying Novy migrations to the target...")
            _run_migrations(target_url)

        target = await asyncpg.connect(target_url)
        try:
            target_counts = await _counts(target)
            _print_counts("\nTarget rows:", target_counts)

            existing = {
                table: count for table, count in target_counts.items() if count not in (None, 0)
            }
            if existing:
                print("\nTarget is not empty; refusing to overwrite existing rows.")
                return 2
            if not execute:
                print("\nDry run only. Re-run with --execute to migrate.")
                return 0
            missing = [table for table, count in target_counts.items() if count is None]
            if missing:
                print(f"\nTarget migrations did not create: {', '.join(missing)}")
                return 2

            print("\nCopying rows in one target transaction...")
            async with target.transaction():
                for table in TABLES:
                    copied = await _copy_table(source, target, table)
                    print(f"  {table:<22} {copied:>12}")

            verified = await _counts(target)
            expected = {table: count or 0 for table, count in source_counts.items()}
            actual = {table: count or 0 for table, count in verified.items()}
            if expected != actual:
                print("\nRow-count verification failed; inspect the target before cutover.")
                return 1
            print("\nMigration verified. Update NOVY_DATABASE_URL and restart the backend.")
            return 0
        finally:
            await target.close()
    finally:
        await source.close()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-url", help="New PostgreSQL session-pooler URL")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Apply migrations and copy rows; otherwise perform a dry run",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    target_url = args.target_url or settings.migration_target_database_url.get_secret_value()
    if not target_url:
        print(
            "Set NOVY_MIGRATION_TARGET_DATABASE_URL in .env or pass --target-url. "
            "No migration was attempted."
        )
        return 2
    return asyncio.run(migrate(target_url, execute=args.execute))


if __name__ == "__main__":
    raise SystemExit(main())
