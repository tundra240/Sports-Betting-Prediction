from pathlib import Path

import duckdb

from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent


def _write_migration(directory: Path, filename: str, sql: str) -> None:
    (directory / filename).write_text(sql, encoding="utf-8")


def test_migrations_apply_forward_from_an_empty_database(tmp_path: Path) -> None:
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    _write_migration(
        migrations_dir, "0001_create_widgets.sql", "CREATE TABLE widgets (id INTEGER, name TEXT);"
    )
    _write_migration(
        migrations_dir, "0002_seed_widgets.sql", "INSERT INTO widgets VALUES (1, 'a'), (2, 'b');"
    )
    db_path = tmp_path / "test.duckdb"

    applied = apply_migrations(db_path, migrations_dir)

    assert applied == [1, 2]
    con = duckdb.connect(str(db_path))
    try:
        rows = con.execute("SELECT id, name FROM widgets ORDER BY id").fetchall()
        assert rows == [(1, "a"), (2, "b")]
        versions = con.execute("SELECT version FROM schema_version ORDER BY version").fetchall()
        assert versions == [(1,), (2,)]
    finally:
        con.close()


def test_migrations_are_idempotent(tmp_path: Path) -> None:
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    _write_migration(
        migrations_dir, "0001_create_widgets.sql", "CREATE TABLE widgets (id INTEGER);"
    )
    db_path = tmp_path / "test.duckdb"

    first_run = apply_migrations(db_path, migrations_dir)
    second_run = apply_migrations(db_path, migrations_dir)

    assert first_run == [1]
    assert second_run == []

    con = duckdb.connect(str(db_path))
    try:
        count = con.execute("SELECT count(*) FROM schema_version").fetchone()
        assert count == (1,)
    finally:
        con.close()


def test_new_migrations_apply_on_top_of_an_up_to_date_database(tmp_path: Path) -> None:
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    _write_migration(
        migrations_dir, "0001_create_widgets.sql", "CREATE TABLE widgets (id INTEGER);"
    )
    db_path = tmp_path / "test.duckdb"
    apply_migrations(db_path, migrations_dir)

    _write_migration(
        migrations_dir, "0002_add_widget_name.sql", "ALTER TABLE widgets ADD COLUMN name TEXT;"
    )
    applied = apply_migrations(db_path, migrations_dir)

    assert applied == [2]


def test_real_core_migrations_apply_cleanly(tmp_path: Path) -> None:
    db_path = tmp_path / "core.duckdb"

    applied = apply_migrations(db_path, REPO_ROOT / "migrations" / "core")

    assert applied
    con = duckdb.connect(str(db_path))
    try:
        con.execute("SELECT provider, last_cursor, updated_at FROM ingest_watermark")
    finally:
        con.close()
