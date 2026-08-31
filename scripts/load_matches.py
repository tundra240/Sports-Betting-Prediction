#!/usr/bin/env python3
"""Load the football-data.co.uk CSV archive into core.duckdb's `matches`
table. Run scripts/archive_csvs.py and scripts/run_migrations.py core
first.

Usage:
    uv run python scripts/load_matches.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from footquant.config import Settings
from footquant.data_pipeline.matches_loader import load_archive
from footquant.logging import configure_logging, get_logger

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "football_data_co_uk"


def main() -> int:
    configure_logging()
    logger = get_logger("load_matches")

    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        report = load_archive(con, DATA_DIR)
    finally:
        con.close()

    logger.info(
        "load.complete",
        files_loaded=report.files_loaded,
        rows_read=report.rows_read,
        rows_skipped_incomplete=report.rows_skipped_incomplete,
        rows_deduplicated=report.rows_deduplicated,
        rows_loaded=report.rows_loaded,
    )
    print(
        f"Loaded {report.rows_loaded} matches from {report.files_loaded} files "
        f"({report.rows_skipped_incomplete} incomplete rows skipped, "
        f"{report.rows_deduplicated} duplicates dropped)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
