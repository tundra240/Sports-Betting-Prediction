from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pytest

from footquant.data_pipeline.matches_loader import load_archive
from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent

MODERN_CSV = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,Referee,"
    "HS,AS,HST,AST,HF,AF,HC,AC,HY,AY,HR,AR,"
    "B365H,B365D,B365A,WHH,WHD,WHA,PSH,PSD,PSA,PSCH,PSCD,PSCA,"
    "AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
    "E0,11/08/2023,20:00,Burnley,Man City,0,3,A,0,2,A,C Pawson,"
    "6,17,1,8,11,8,6,5,0,0,1,0,"
    "8,5.5,1.33,8,5.25,1.33,8.58,5.51,1.37,9.02,5.35,1.35,"
    "9.27,5.45,1.33,1.85,2.03\n"
    # A future fixture row with no result yet — should be skipped as incomplete.
    "E0,19/08/2023,15:00,Arsenal,Fulham,,,,,,,,"
    ",,,,,,,,,,,,"
    ",,,,,,,,,,,,"
    ",,,,\n"
)

OLD_CSV = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\nE0,14/08/93,Arsenal,Coventry,0,3,A\n"

DUPLICATE_CSV = (
    "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\n"
    "E0,14/08/93,Arsenal,Coventry,0,3,A\n"
    "E0,14/08/93,Arsenal,Coventry,0,3,A\n"
)


def _make_core_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "core.duckdb"
    apply_migrations(db_path, REPO_ROOT / "migrations" / "core")
    return db_path


def _write_archive(data_dir: Path, division: str, season: str, content: str) -> None:
    path = data_dir / "raw" / division / f"{season}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_load_archive_parses_modern_rows_and_skips_incomplete_ones(tmp_path: Path) -> None:
    data_dir = tmp_path / "archive"
    _write_archive(data_dir, "E0", "2324", MODERN_CSV)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        report = load_archive(con, data_dir)
        assert report.rows_read == 2
        assert report.rows_skipped_incomplete == 1
        assert report.rows_loaded == 1

        row = con.execute(
            "SELECT division, season, match_date, home_team, away_team, "
            "home_goals, away_goals, result, referee, bet365_home, "
            "pinnacle_close_home, market_avg_close_over_2_5 "
            "FROM matches"
        ).fetchone()
        assert row == (
            "E0",
            "2324",
            date(2023, 8, 11),
            "Burnley",
            "Man City",
            0,
            3,
            "A",
            "C Pawson",
            8.0,
            9.02,
            1.85,
        )
    finally:
        con.close()


def test_load_archive_handles_two_digit_year_dates(tmp_path: Path) -> None:
    data_dir = tmp_path / "archive"
    _write_archive(data_dir, "E0", "9394", OLD_CSV)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        load_archive(con, data_dir)
        match_date = con.execute("SELECT match_date FROM matches").fetchone()
        assert match_date == (date(1993, 8, 14),)
    finally:
        con.close()


def test_load_archive_deduplicates_identical_fixtures(tmp_path: Path) -> None:
    data_dir = tmp_path / "archive"
    _write_archive(data_dir, "E0", "9394", DUPLICATE_CSV)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        report = load_archive(con, data_dir)
        assert report.rows_read == 2
        assert report.rows_deduplicated == 1
        assert report.rows_loaded == 1
        count = con.execute("SELECT count(*) FROM matches").fetchone()
        assert count == (1,)
    finally:
        con.close()


def test_load_archive_replaces_table_contents_on_rerun(tmp_path: Path) -> None:
    data_dir = tmp_path / "archive"
    _write_archive(data_dir, "E0", "9394", OLD_CSV)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        load_archive(con, data_dir)
        load_archive(con, data_dir)  # rerun should not duplicate rows
        count = con.execute("SELECT count(*) FROM matches").fetchone()
        assert count == (1,)
    finally:
        con.close()


def test_load_archive_with_no_files_is_a_no_op(tmp_path: Path) -> None:
    data_dir = tmp_path / "archive"
    (data_dir / "raw").mkdir(parents=True)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        report = load_archive(con, data_dir)
        assert report == report.__class__(0, 0, 0, 0, 0)
    finally:
        con.close()


@pytest.mark.parametrize(
    ("division", "expected_id_prefix"),
    [("E0", "E0-9394-1993-08-14-Arsenal-Coventry")],
)
def test_match_id_is_stable_and_human_readable(
    tmp_path: Path, division: str, expected_id_prefix: str
) -> None:
    data_dir = tmp_path / "archive"
    _write_archive(data_dir, division, "9394", OLD_CSV)
    db_path = _make_core_db(tmp_path)

    con = duckdb.connect(str(db_path))
    try:
        load_archive(con, data_dir)
        match_id = con.execute("SELECT match_id FROM matches").fetchone()
        assert match_id == (expected_id_prefix,)
    finally:
        con.close()
