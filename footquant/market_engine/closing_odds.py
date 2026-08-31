"""Selects the best available closing-price source per match — Pinnacle
preferred as the sharpest benchmark, market average as a fallback where
Pinnacle isn't published — and de-vigs it (P1-12).
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import polars as pl

from footquant.market_engine.devig import multiplicative_devig


@dataclass(frozen=True)
class DevigResult:
    match_id: str
    source: str  # "pinnacle" | "market_average"
    prob_home: float
    prob_draw: float
    prob_away: float


def compute_devigged_closing_odds(con: duckdb.DuckDBPyConnection) -> list[DevigResult]:
    rows = con.execute("""
        SELECT match_id, pinnacle_close_home, pinnacle_close_draw, pinnacle_close_away,
               market_avg_close_home, market_avg_close_draw, market_avg_close_away
        FROM matches
        WHERE (pinnacle_close_home IS NOT NULL
               AND pinnacle_close_draw IS NOT NULL
               AND pinnacle_close_away IS NOT NULL)
           OR (market_avg_close_home IS NOT NULL
               AND market_avg_close_draw IS NOT NULL
               AND market_avg_close_away IS NOT NULL)
    """).fetchall()

    results = []
    for match_id, ph, pd, pa, mh, md, ma in rows:
        if ph is not None and pd is not None and pa is not None:
            source = "pinnacle"
            prices = {"home": ph, "draw": pd, "away": pa}
        else:
            source = "market_average"
            prices = {"home": mh, "draw": md, "away": ma}
        probs = multiplicative_devig(prices)
        results.append(DevigResult(match_id, source, probs["home"], probs["draw"], probs["away"]))
    return results


def store_devigged_closing_odds(con: duckdb.DuckDBPyConnection, results: list[DevigResult]) -> None:
    con.execute("DELETE FROM devigged_closing_odds")
    if not results:
        return

    # A plain executemany() commits (or at least round-trips) per row by
    # default, which is fine for a handful of rows in a test but took
    # minutes for the real archive's ~15k matches. Registering the whole
    # batch as one relation and inserting via SELECT is the same
    # bulk-load pattern matches_loader.py already uses, and is close to
    # instant by comparison.
    rows = pl.DataFrame(
        {
            "match_id": [r.match_id for r in results],
            "source": [r.source for r in results],
            "prob_home": [r.prob_home for r in results],
            "prob_draw": [r.prob_draw for r in results],
            "prob_away": [r.prob_away for r in results],
        }
    )
    con.register("devig_rows", rows)
    con.execute("""
        INSERT INTO devigged_closing_odds (match_id, source, prob_home, prob_draw, prob_away)
        SELECT match_id, source, prob_home, prob_draw, prob_away FROM devig_rows
    """)
    con.unregister("devig_rows")
