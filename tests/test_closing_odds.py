from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from footquant.db.migrate import apply_migrations
from footquant.market_engine.closing_odds import (
    compute_devigged_closing_odds,
    store_devigged_closing_odds,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def con(tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    db_path = tmp_path / "core.duckdb"
    apply_migrations(db_path, REPO_ROOT / "migrations" / "core")
    connection = duckdb.connect(str(db_path))
    yield connection
    connection.close()


def _insert_match(con: duckdb.DuckDBPyConnection, match_id: str, **odds: float | None) -> None:
    columns = ["match_id", "division", "season", "match_date", "home_team", "away_team"]
    values: list[object] = [match_id, "E0", "2324", "2024-01-01", "Home", "Away"]
    columns += ["home_goals", "away_goals", "result", "source_file"]
    values += [1, 0, "H", "test.csv"]
    for col, val in odds.items():
        columns.append(col)
        values.append(val)
    placeholders = ", ".join("?" for _ in values)
    con.execute(f"INSERT INTO matches ({', '.join(columns)}) VALUES ({placeholders})", values)


def test_prefers_pinnacle_when_available(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(
        con,
        "m1",
        pinnacle_close_home=2.0,
        pinnacle_close_draw=4.0,
        pinnacle_close_away=4.0,
        market_avg_close_home=1.9,
        market_avg_close_draw=3.8,
        market_avg_close_away=3.9,
    )
    results = compute_devigged_closing_odds(con)
    assert len(results) == 1
    assert results[0].source == "pinnacle"
    assert results[0].prob_home == pytest.approx(0.5)


def test_falls_back_to_market_average_when_pinnacle_missing(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(
        con,
        "m1",
        market_avg_close_home=2.0,
        market_avg_close_draw=4.0,
        market_avg_close_away=4.0,
    )
    results = compute_devigged_closing_odds(con)
    assert len(results) == 1
    assert results[0].source == "market_average"
    assert results[0].prob_home == pytest.approx(0.5)


def test_skips_matches_with_no_usable_closing_source(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(con, "m1")  # no odds at all
    results = compute_devigged_closing_odds(con)
    assert results == []


def test_probabilities_sum_to_one_and_are_stored(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(
        con, "m1", pinnacle_close_home=2.5, pinnacle_close_draw=3.4, pinnacle_close_away=2.9
    )
    results = compute_devigged_closing_odds(con)
    store_devigged_closing_odds(con, results)

    row = con.execute(
        "SELECT source, prob_home, prob_draw, prob_away FROM devigged_closing_odds WHERE match_id = 'm1'"
    ).fetchone()
    assert row is not None
    source, ph, pd, pa = row
    assert source == "pinnacle"
    assert ph + pd + pa == pytest.approx(1.0)


def test_store_is_idempotent_on_rerun(con: duckdb.DuckDBPyConnection) -> None:
    _insert_match(
        con, "m1", pinnacle_close_home=2.5, pinnacle_close_draw=3.4, pinnacle_close_away=2.9
    )
    results = compute_devigged_closing_odds(con)
    store_devigged_closing_odds(con, results)
    store_devigged_closing_odds(con, results)

    count = con.execute("SELECT count(*) FROM devigged_closing_odds").fetchone()
    assert count == (1,)
