from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from footquant.data_pipeline.coverage import coverage_by_season, first_season_with_coverage
from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def con(tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    db_path = tmp_path / "core.duckdb"
    apply_migrations(db_path, REPO_ROOT / "migrations" / "core")
    connection = duckdb.connect(str(db_path))

    def row(season: str, with_stats: bool, with_odds: bool) -> tuple[object, ...]:
        return (
            f"E0-{season}-x",
            "E0",
            season,
            "2020-01-01",
            "Home",
            "Away",
            1,
            0,
            "H",
            10 if with_stats else None,  # home_shots
            5 if with_odds else None,  # bet365_home
            f"src/{season}.csv",
        )

    connection.execute(
        """
        INSERT INTO matches (
            match_id, division, season, match_date, home_team, away_team,
            home_goals, away_goals, result, home_shots, bet365_home, source_file
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        row("0001", with_stats=False, with_odds=False),
    )
    connection.execute(
        """
        INSERT INTO matches (
            match_id, division, season, match_date, home_team, away_team,
            home_goals, away_goals, result, home_shots, bet365_home, source_file
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        row("0102", with_stats=True, with_odds=False),
    )
    connection.execute(
        """
        INSERT INTO matches (
            match_id, division, season, match_date, home_team, away_team,
            home_goals, away_goals, result, home_shots, bet365_home, source_file
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        row("0203", with_stats=True, with_odds=True),
    )
    yield connection
    connection.close()


def test_coverage_by_season_reports_correct_fractions(con: duckdb.DuckDBPyConnection) -> None:
    rows = coverage_by_season(con)
    by_season = {r.season: r for r in rows}

    assert by_season["0001"].coverage["shots"] == 0.0
    assert by_season["0102"].coverage["shots"] == 1.0
    assert by_season["0102"].coverage["bet365_odds"] == 0.0
    assert by_season["0203"].coverage["bet365_odds"] == 1.0


def test_first_season_with_coverage_finds_the_earliest_qualifying_season(
    con: duckdb.DuckDBPyConnection,
) -> None:
    rows = coverage_by_season(con)
    first = first_season_with_coverage(rows, threshold=0.9)

    assert first["E0"]["shots"] == "0102"
    assert first["E0"]["bet365_odds"] == "0203"


def test_first_season_with_coverage_is_none_when_never_available(
    con: duckdb.DuckDBPyConnection,
) -> None:
    rows = coverage_by_season(con)
    first = first_season_with_coverage(rows, threshold=0.9)

    assert first["E0"]["pinnacle_odds"] is None
