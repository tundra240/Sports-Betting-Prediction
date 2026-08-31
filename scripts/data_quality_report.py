#!/usr/bin/env python3
"""Produce the data quality report (P1-06) from the loaded matches table,
written to docs/reports/data_quality.md.

Usage:
    uv run python scripts/data_quality_report.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from footquant.config import Settings
from footquant.data_pipeline.data_quality import render_markdown, run_data_quality_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_ROOT / "docs" / "reports" / "data_quality.md"


def main() -> int:
    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        report = run_data_quality_checks(con)
    finally:
        con.close()

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_markdown(report), encoding="utf-8")

    flagged = sum(1 for f in report.findings if f.count)
    print(f"Data quality report: {flagged} check(s) with findings. Written to {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
