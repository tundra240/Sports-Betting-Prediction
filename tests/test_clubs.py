from __future__ import annotations

from pathlib import Path

import duckdb

from footquant.data_pipeline.clubs import build_club_alias_table, canonical_club_id
from footquant.db.migrate import apply_migrations

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_canonical_club_id_slugifies_plain_names() -> None:
    assert canonical_club_id("Arsenal") == "arsenal"
    assert canonical_club_id("Bristol City") == "bristol_city"


def test_canonical_club_id_expands_known_abbreviations() -> None:
    assert canonical_club_id("Man City") == "manchester_city"
    assert canonical_club_id("Nott'm Forest") == "nottingham_forest"


def test_canonical_club_id_merges_known_same_club_variants() -> None:
    assert canonical_club_id("Boston") == canonical_club_id("Boston Utd")
    assert canonical_club_id("Gravesend") == canonical_club_id("Ebbsfleet")


def test_canonical_club_id_does_not_merge_distinct_clubs() -> None:
    assert canonical_club_id("Wimbledon") != canonical_club_id("AFC Wimbledon")
    assert canonical_club_id("Telford United") != canonical_club_id("AFC Telford United")
    assert canonical_club_id("Oxford") != canonical_club_id("Oxford City")


def _make_core_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "core.duckdb"
    apply_migrations(db_path, REPO_ROOT / "migrations" / "core")
    return db_path


def _insert_match(con: duckdb.DuckDBPyConnection, home: str, away: str, season: str) -> None:
    con.execute(
        """
        INSERT INTO matches (
            match_id, division, season, match_date, home_team, away_team,
            home_goals, away_goals, result, source_file
        ) VALUES (?, 'E0', ?, '2020-01-01', ?, ?, 1, 0, 'H', 'test.csv')
        """,
        [f"{home}-{away}-{season}", season, home, away],
    )


def test_build_club_alias_table_covers_home_and_away_teams(tmp_path: Path) -> None:
    db_path = _make_core_db(tmp_path)
    con = duckdb.connect(str(db_path))
    try:
        _insert_match(con, "Arsenal", "Man City", "9394")
        _insert_match(con, "Boston", "Everton", "0203")
        _insert_match(con, "Chelsea", "Boston Utd", "2425")

        n_aliases = build_club_alias_table(con)
        assert n_aliases == 6  # Arsenal, Man City, Boston, Everton, Chelsea, Boston Utd

        rows = dict(con.execute("SELECT raw_name, club_id FROM club_alias").fetchall())
        assert rows["Arsenal"] == "arsenal"
        assert rows["Man City"] == "manchester_city"
        assert rows["Boston"] == rows["Boston Utd"] == "boston_united"
    finally:
        con.close()


def test_build_club_alias_table_is_idempotent(tmp_path: Path) -> None:
    db_path = _make_core_db(tmp_path)
    con = duckdb.connect(str(db_path))
    try:
        _insert_match(con, "Arsenal", "Everton", "9394")
        build_club_alias_table(con)
        n_second_run = build_club_alias_table(con)
        count = con.execute("SELECT count(*) FROM club_alias").fetchone()

        assert n_second_run == 2
        assert count == (2,)
    finally:
        con.close()
