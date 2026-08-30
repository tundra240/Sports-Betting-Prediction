#!/usr/bin/env python3
"""Apply pending SQL migrations to a footquant DuckDB database.

Usage:
    uv run python scripts/run_migrations.py core
    uv run python scripts/run_migrations.py market
"""

from __future__ import annotations

import argparse
from pathlib import Path

from footquant.config import Settings
from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_ROOT = REPO_ROOT / "migrations"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", choices=["core", "market"])
    args = parser.parse_args()

    settings = Settings()
    db_path = settings.core_duckdb_path if args.database == "core" else settings.market_duckdb_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    applied = apply_migrations(db_path, MIGRATIONS_ROOT / args.database)
    if applied:
        print(f"Applied {len(applied)} migration(s) to {db_path}: {applied}")
    else:
        print(f"{db_path} already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
