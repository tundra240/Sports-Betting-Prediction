#!/usr/bin/env python3
"""Archive football-data.co.uk match CSVs (divisions E0, E1, E2, E3, EC)
into data/football_data_co_uk/raw/, with a checksummed manifest.

The archive is fully reproducible: delete data/football_data_co_uk/ and
rerun this script to rebuild it from scratch.

Usage:
    uv run python scripts/archive_csvs.py
    uv run python scripts/archive_csvs.py --force
"""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx

from footquant.data_pipeline.football_data_co_uk import archive_all, manifest_summary
from footquant.logging import configure_logging, get_logger

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "football_data_co_uk"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true", help="re-download every file even if unchanged"
    )
    args = parser.parse_args()

    configure_logging()
    logger = get_logger("archive_csvs")

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        archived = archive_all(client, DATA_DIR, force=args.force)

    summary = manifest_summary(archived)
    logger.info(
        "archive.complete",
        total_files=summary["total_files"],
        changed_files=summary["changed_files"],
        total_bytes=summary["total_bytes"],
        divisions=summary["by_division"],
    )
    print(
        f"Archived {summary['total_files']} division/season files "
        f"({summary['changed_files']} changed) to {DATA_DIR}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
