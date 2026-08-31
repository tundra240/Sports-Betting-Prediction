from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from footquant.data_pipeline.data_quality import DataQualityReport, Finding, run_data_quality_checks
from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent

_BASE_COLUMNS = (
    "match_id, division, season, match_date, home_team, away_team, "
    "home_goals, away_goals, result, source_file"
)


@pytest.fixture
def con(tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    db_path = tmp_path / "core.duckdb"
    apply_migrations(db_path, REPO_ROOT / "migrations" / "core")
    connection = duckdb.connect(str(db_path))
    yield connection
    connection.close()


def _insert(con: duckdb.DuckDBPyConnection, **overrides: object) -> None:
    defaults: dict[str, object] = {
        "match_id": "m1",
        "division": "E0",
        "season": "2324",
        "match_date": "2023-09-01",
        "home_team": "Home",
        "away_team": "Away",
        "home_goals": 2,
        "away_goals": 1,
        "result": "H",
        "source_file": "test.csv",
    }
    defaults.update(overrides)
    columns = ", ".join(defaults.keys())
    placeholders = ", ".join("?" for _ in defaults)
    con.execute(f"INSERT INTO matches ({columns}) VALUES ({placeholders})", list(defaults.values()))


def _finding(report: DataQualityReport, name: str) -> Finding:
    return next(f for f in report.findings if f.check == name)


def test_clean_data_has_no_findings(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con)
    report = run_data_quality_checks(con)
    assert all(f.count == 0 for f in report.findings)


def test_detects_result_inconsistent_with_goals(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con, home_goals=1, away_goals=2, result="H")  # away actually won
    report = run_data_quality_checks(con)
    assert _finding(report, "result_inconsistent_with_goals").count == 1


def test_detects_shots_on_target_exceeding_shots(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con, home_shots=3, home_shots_on_target=5)
    report = run_data_quality_checks(con)
    assert _finding(report, "shots_on_target_exceed_shots").count == 1


def test_detects_halftime_goals_exceeding_fulltime(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con, home_goals=1, ht_home_goals=2)
    report = run_data_quality_checks(con)
    assert _finding(report, "halftime_goals_exceed_fulltime").count == 1


def test_detects_non_positive_decimal_odds(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con, bet365_home=0.0)
    report = run_data_quality_checks(con)
    assert _finding(report, "non_positive_decimal_odds").count == 1


def test_detects_duplicate_fixtures(con: duckdb.DuckDBPyConnection) -> None:
    _insert(con, match_id="m1")
    _insert(con, match_id="m2")  # same division/season/date/teams, different id
    report = run_data_quality_checks(con)
    assert _finding(report, "duplicate_fixtures").count == 1


def test_detects_season_boundary_errors(con: duckdb.DuckDBPyConnection) -> None:
    # Season "2324" should run roughly June 2023 - July 2024.
    _insert(con, match_date="2020-01-01")
    report = run_data_quality_checks(con)
    assert _finding(report, "season_boundary_errors").count == 1


def test_detects_unexpected_match_count(con: duckdb.DuckDBPyConnection) -> None:
    # Four teams (A-D) but only two matches played: nowhere near the
    # 4*3=12 a full round-robin would need.
    _insert(con, match_id="m1", home_team="A", away_team="B")
    _insert(con, match_id="m2", home_team="C", away_team="D")
    report = run_data_quality_checks(con)
    assert _finding(report, "unexpected_match_count").count == 1
