"""Plain-SQL migration runner for the project's DuckDB files.

Migrations are `NNNN_description.sql` files applied in version order.
A `schema_version` table (created automatically on first run) tracks
which versions have already been applied to a given database file, so
re-running against an up-to-date database is a no-op.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import duckdb

_MIGRATION_FILENAME_RE = re.compile(r"^(?P<version>\d{4})_(?P<name>[a-zA-Z0-9_]+)\.sql$")


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def _load_migrations(migrations_dir: Path) -> list[Migration]:
    migrations = []
    for path in sorted(migrations_dir.glob("*.sql")):
        match = _MIGRATION_FILENAME_RE.match(path.name)
        if not match:
            raise ValueError(f"Migration filename must match NNNN_name.sql, got: {path.name}")
        migrations.append(
            Migration(
                version=int(match.group("version")),
                name=match.group("name"),
                sql=path.read_text(encoding="utf-8"),
            )
        )

    versions = [m.version for m in migrations]
    if len(versions) != len(set(versions)):
        raise ValueError(f"Duplicate migration version numbers in {migrations_dir}")
    return migrations


def apply_migrations(db_path: Path, migrations_dir: Path) -> list[int]:
    """Apply any pending migrations in `migrations_dir` to `db_path`, in
    version order, each in its own transaction. Safe to call repeatedly:
    already-applied versions are skipped. Returns the versions newly
    applied (empty if the database was already up to date).
    """
    migrations = _load_migrations(migrations_dir)

    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_version (
                version     INTEGER PRIMARY KEY,
                name        TEXT NOT NULL,
                applied_at  TIMESTAMP NOT NULL DEFAULT current_timestamp
            )
            """
        )
        already_applied = {
            row[0] for row in con.execute("SELECT version FROM schema_version").fetchall()
        }

        newly_applied: list[int] = []
        for migration in migrations:
            if migration.version in already_applied:
                continue
            con.execute("BEGIN TRANSACTION")
            try:
                con.execute(migration.sql)
                con.execute(
                    "INSERT INTO schema_version (version, name) VALUES (?, ?)",
                    [migration.version, migration.name],
                )
            except Exception:
                con.execute("ROLLBACK")
                raise
            else:
                con.execute("COMMIT")
            newly_applied.append(migration.version)

        return newly_applied
    finally:
        con.close()
