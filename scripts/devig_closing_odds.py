#!/usr/bin/env python3
"""Compute and store de-vigged closing-price probabilities for every
match with a usable closing-odds source (P1-12). Run scripts/load_matches.py first.

Usage:
    uv run python scripts/devig_closing_odds.py
"""

from __future__ import annotations

from collections import Counter

import duckdb

from footquant.config import Settings
from footquant.market_engine.closing_odds import (
    compute_devigged_closing_odds,
    store_devigged_closing_odds,
)


def main() -> int:
    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        results = compute_devigged_closing_odds(con)
        store_devigged_closing_odds(con, results)
    finally:
        con.close()

    by_source = Counter(r.source for r in results)
    print(f"De-vigged {len(results)} matches: {dict(by_source)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
