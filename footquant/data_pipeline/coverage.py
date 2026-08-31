"""Column availability audit (P1-03): maps exactly which divisions and
seasons carry match stats and closing-odds columns, so downstream
modelling knows what's usable for which period instead of discovering
silent gaps mid-backtest.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

_INDICATORS = [
    ("shots", "home_shots"),
    ("shots_on_target", "home_shots_on_target"),
    ("corners", "home_corners"),
    ("cards", "home_yellow"),
    ("referee", "referee"),
    ("bet365_odds", "bet365_home"),
    ("pinnacle_odds", "pinnacle_close_home"),
    ("closing_market_odds", "market_avg_close_home"),
]

_FULL_COVERAGE_THRESHOLD = 0.9


@dataclass(frozen=True)
class SeasonCoverage:
    division: str
    season: str
    n_matches: int
    coverage: dict[str, float]  # indicator name -> fraction non-null


def coverage_by_season(con: duckdb.DuckDBPyConnection) -> list[SeasonCoverage]:
    coverage_exprs = ", ".join(
        f"avg(CASE WHEN {column} IS NOT NULL THEN 1.0 ELSE 0.0 END) AS {name}"
        for name, column in _INDICATORS
    )
    rows = con.execute(f"""
        SELECT division, season, count(*) AS n_matches, {coverage_exprs}
        FROM matches
        GROUP BY division, season
        ORDER BY division, season
    """).fetchall()

    results = []
    for row in rows:
        division, season, n_matches, *values = row
        coverage = dict(zip((name for name, _ in _INDICATORS), values, strict=True))
        results.append(SeasonCoverage(division, season, n_matches, coverage))
    return results


def first_season_with_coverage(
    rows: list[SeasonCoverage], threshold: float = _FULL_COVERAGE_THRESHOLD
) -> dict[str, dict[str, str | None]]:
    """For each division, the first season each indicator reaches
    `threshold` non-null coverage — None if it never does.
    """
    by_division: dict[str, dict[str, str | None]] = {}
    for row in rows:
        indicators = by_division.setdefault(row.division, dict.fromkeys(n for n, _ in _INDICATORS))
        for name, _ in _INDICATORS:
            if indicators[name] is None and row.coverage[name] >= threshold:
                indicators[name] = row.season
    return by_division


def render_markdown(rows: list[SeasonCoverage]) -> str:
    first_available = first_season_with_coverage(rows)
    lines = [
        "# Column coverage audit (P1-03)",
        "",
        (
            f'Threshold for "available": >= {_FULL_COVERAGE_THRESHOLD:.0%} of matches in a '
            "season have a non-null value."
        ),
        "",
        "## First season each indicator becomes available, per division",
        "",
        "| Division | " + " | ".join(name for name, _ in _INDICATORS) + " |",
        "|---" * (len(_INDICATORS) + 1) + "|",
    ]
    for division in sorted(first_available):
        indicators = first_available[division]
        cells = [indicators[name] or "never" for name, _ in _INDICATORS]
        lines.append(f"| {division} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "## Full per-season detail",
        "",
        "| Division | Season | Matches | " + " | ".join(name for name, _ in _INDICATORS) + " |",
        "|---" * (len(_INDICATORS) + 3) + "|",
    ]
    for row in rows:
        cells = [f"{row.coverage[name]:.0%}" for name, _ in _INDICATORS]
        lines.append(
            f"| {row.division} | {row.season} | {row.n_matches} | " + " | ".join(cells) + " |"
        )

    return "\n".join(lines) + "\n"
