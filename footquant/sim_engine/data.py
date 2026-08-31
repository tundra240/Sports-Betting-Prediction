"""Loads matches into a Polars frame ready for model fitting, with
home/away teams already resolved to their canonical club_id via
club_alias — every model in this package works in club_id space, not
raw team-name space, so a club's history carries across promotion and
relegation (see data_pipeline/clubs.py) automatically.
"""

from __future__ import annotations

import duckdb
import polars as pl


def load_matches_for_modelling(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    arrow = con.execute("""
        SELECT
            m.match_id,
            m.division,
            m.season,
            m.match_date,
            ha.club_id AS home_club_id,
            aa.club_id AS away_club_id,
            m.home_goals,
            m.away_goals,
            m.result
        FROM matches m
        JOIN club_alias ha ON ha.raw_name = m.home_team
        JOIN club_alias aa ON aa.raw_name = m.away_team
        ORDER BY m.match_date
    """).arrow()
    frame = pl.from_arrow(arrow)
    assert isinstance(frame, pl.DataFrame)
    return frame
