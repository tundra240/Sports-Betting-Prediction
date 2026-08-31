"""Club name canonicalisation (P1-04). football-data.co.uk is internally
consistent about a raw team name within its own data for the most part,
but a handful of clubs are recorded under genuinely different strings
across time — because the club itself was renamed (Gravesend & Northfleet
-> Ebbsfleet United, 2007 — confirmed here by the season ranges not
overlapping and picking up exactly where the old name leaves off) or the
source's own naming drifted (Boston / Boston Utd, both meaning Boston
United, separated by a gap where the club dropped out of these
divisions entirely). Those are the cases that actually break "track a
club across divisions and decades" if left unmapped, so the manual
override table below focuses on them, plus a batch of the more common
abbreviations. Everything else falls back to a stable slug of its own
raw name — not necessarily the club's full official name, but
consistent and unique, which is what a canonical ID actually requires.

Reformed/phoenix clubs are deliberately NOT merged with their
predecessor — e.g. AFC Telford United after the original Telford
United's 2004 dissolution, or AFC Wimbledon after the original Wimbledon
FC relocated and became MK Dons. Those are different legal
organisations, not the same club continuing under a new name, and
conflating them would misrepresent exactly the kind of club history this
table exists to get right.
"""

from __future__ import annotations

import re

import duckdb

MANUAL_OVERRIDES: dict[str, str] = {
    # Genuine same-club cases: the source recorded one club under two
    # different strings across its history (verified against season
    # ranges — see module docstring).
    "Boston": "boston_united",
    "Boston Utd": "boston_united",
    "Gravesend": "ebbsfleet_united",
    "Ebbsfleet": "ebbsfleet_united",
    # Common abbreviations worth expanding to their full name.
    "Man City": "manchester_city",
    "Man United": "manchester_united",
    "Nott'm Forest": "nottingham_forest",
    "West Brom": "west_bromwich_albion",
    "QPR": "queens_park_rangers",
    "Wolves": "wolverhampton_wanderers",
    "Sheffield Weds": "sheffield_wednesday",
    "Sheffield United": "sheffield_united",
    "Bristol Rvs": "bristol_rovers",
    "Bristol City": "bristol_city",
    "Tottenham": "tottenham_hotspur",
    "Dag and Red": "dagenham_and_redbridge",
    "Rushden & D": "rushden_and_diamonds",
    "Peterboro": "peterborough_united",
}


def _slugify(name: str) -> str:
    slug = name.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    return slug.strip("_")


def canonical_club_id(raw_name: str) -> str:
    if raw_name in MANUAL_OVERRIDES:
        return MANUAL_OVERRIDES[raw_name]
    return _slugify(raw_name)


def build_club_alias_table(con: duckdb.DuckDBPyConnection) -> int:
    """(Re)populates club_alias from every distinct team name currently in
    `matches`. Returns the number of aliases written.
    """
    names = con.execute(
        "SELECT DISTINCT home_team AS name FROM matches "
        "UNION SELECT DISTINCT away_team FROM matches"
    ).fetchall()

    con.execute("DELETE FROM club_alias")
    rows = [(name, canonical_club_id(name)) for (name,) in names]
    con.executemany("INSERT INTO club_alias (raw_name, club_id) VALUES (?, ?)", rows)
    return len(rows)
