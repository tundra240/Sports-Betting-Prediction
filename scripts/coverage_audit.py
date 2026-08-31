#!/usr/bin/env python3
"""Produce the column coverage audit (P1-03) from the loaded matches
table, written to docs/reports/column_coverage.md.

Usage:
    uv run python scripts/coverage_audit.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from footquant.config import Settings
from footquant.data_pipeline.coverage import coverage_by_season, render_markdown

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_ROOT / "docs" / "reports" / "column_coverage.md"


def main() -> int:
    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        rows = coverage_by_season(con)
    finally:
        con.close()

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_markdown(rows), encoding="utf-8")
    print(f"Wrote coverage audit for {len(rows)} division/season combinations to {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
