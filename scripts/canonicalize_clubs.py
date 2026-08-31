#!/usr/bin/env python3
"""Populate club_alias from the distinct team names in matches (P1-04).
Run scripts/load_matches.py first.

Usage:
    uv run python scripts/canonicalize_clubs.py
"""

from __future__ import annotations

import duckdb

from footquant.config import Settings
from footquant.data_pipeline.clubs import build_club_alias_table


def main() -> int:
    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        n_aliases = build_club_alias_table(con)
        result = con.execute("SELECT count(DISTINCT club_id) FROM club_alias").fetchone()
        assert result is not None
        n_clubs = result[0]
    finally:
        con.close()

    print(f"Mapped {n_aliases} raw team names to {n_clubs} canonical clubs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
