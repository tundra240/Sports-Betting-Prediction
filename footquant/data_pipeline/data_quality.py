"""Data quality report (P1-06): impossible values, duplicate fixtures,
wrong match counts per season, and season boundary errors. Null-rate
coverage by era specifically lives in coverage.py (P1-03) — this module
covers everything else the roadmap asks for.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import duckdb

from footquant.data_pipeline.football_data_co_uk import season_start_year


def _scalar(con: duckdb.DuckDBPyConnection, sql: str, params: list[object] | None = None) -> int:
    row = con.execute(sql, params) if params is not None else con.execute(sql)
    result = row.fetchone()
    assert result is not None
    return int(result[0])


_IMPOSSIBLE_VALUE_CHECKS: list[tuple[str, str]] = [
    ("negative_goals", "home_goals < 0 OR away_goals < 0"),
    (
        "result_inconsistent_with_goals",
        (
            "(result = 'H' AND home_goals <= away_goals) OR "
            "(result = 'A' AND away_goals <= home_goals) OR "
            "(result = 'D' AND home_goals != away_goals)"
        ),
    ),
    (
        "shots_on_target_exceed_shots",
        (
            "(home_shots IS NOT NULL AND home_shots_on_target IS NOT NULL "
            "AND home_shots_on_target > home_shots) OR "
            "(away_shots IS NOT NULL AND away_shots_on_target IS NOT NULL "
            "AND away_shots_on_target > away_shots)"
        ),
    ),
    (
        "halftime_goals_exceed_fulltime",
        (
            "(ht_home_goals IS NOT NULL AND ht_home_goals > home_goals) OR "
            "(ht_away_goals IS NOT NULL AND ht_away_goals > away_goals)"
        ),
    ),
    (
        "non_positive_decimal_odds",
        (
            "bet365_home <= 1.0 OR bet365_draw <= 1.0 OR bet365_away <= 1.0 OR "
            "pinnacle_close_home <= 1.0 OR pinnacle_close_draw <= 1.0 OR pinnacle_close_away <= 1.0"
        ),
    ),
]


@dataclass(frozen=True)
class Finding:
    check: str
    description: str
    count: int
    examples: list[str]


@dataclass(frozen=True)
class DataQualityReport:
    total_matches: int
    findings: list[Finding]


def _impossible_values(con: duckdb.DuckDBPyConnection) -> list[Finding]:
    findings = []
    for name, predicate in _IMPOSSIBLE_VALUE_CHECKS:
        count = _scalar(con, f"SELECT count(*) FROM matches WHERE {predicate}")
        examples: list[str] = []
        if count:
            examples = [
                row[0]
                for row in con.execute(
                    f"SELECT match_id FROM matches WHERE {predicate} LIMIT 5"
                ).fetchall()
            ]
        findings.append(Finding(name, predicate, count, examples))
    return findings


def _duplicate_fixtures(con: duckdb.DuckDBPyConnection) -> Finding:
    rows = con.execute("""
        SELECT division, season, match_date, home_team, away_team, count(*) AS n
        FROM matches
        GROUP BY division, season, match_date, home_team, away_team
        HAVING count(*) > 1
    """).fetchall()
    examples = [f"{r[0]}/{r[1]} {r[2]} {r[3]} vs {r[4]} (x{r[5]})" for r in rows[:5]]
    return Finding(
        "duplicate_fixtures",
        "same division/season/date/home_team/away_team appearing more than once",
        len(rows),
        examples,
    )


def _season_match_count_anomalies(con: duckdb.DuckDBPyConnection, tolerance: int = 2) -> Finding:
    rows = con.execute(
        """
        WITH team_counts AS (
            SELECT division, season, count(DISTINCT team) AS n_teams
            FROM (
                SELECT division, season, home_team AS team FROM matches
                UNION
                SELECT division, season, away_team AS team FROM matches
            )
            GROUP BY division, season
        ),
        match_counts AS (
            SELECT division, season, count(*) AS n_matches
            FROM matches
            GROUP BY division, season
        )
        SELECT m.division, m.season, m.n_matches, t.n_teams, t.n_teams * (t.n_teams - 1) AS expected
        FROM match_counts m
        JOIN team_counts t USING (division, season)
        WHERE abs(m.n_matches - t.n_teams * (t.n_teams - 1)) > ?
        ORDER BY division, season
        """,
        [tolerance],
    ).fetchall()
    examples = [f"{r[0]}/{r[1]}: {r[2]} matches, {r[3]} teams, expected {r[4]}" for r in rows[:10]]
    return Finding(
        "unexpected_match_count",
        f"actual match count differs from n_teams*(n_teams-1) by more than {tolerance} "
        "(round-robin assumption — a genuinely disrupted season, e.g. COVID-shortened, "
        "or an in-progress current season, will legitimately trip this)",
        len(rows),
        examples,
    )


def _season_boundary_errors(con: duckdb.DuckDBPyConnection) -> Finding:
    rows = con.execute("SELECT match_id, season, match_date FROM matches").fetchall()
    bad = []
    for match_id, season, match_date in rows:
        start_year = season_start_year(season)
        lower = date(start_year, 6, 1)
        upper = date(start_year + 1, 7, 31)
        if not (lower <= match_date <= upper):
            bad.append(f"{match_id} ({match_date})")
    return Finding(
        "season_boundary_errors",
        "match_date falls outside a plausible window for its season label",
        len(bad),
        bad[:10],
    )


def run_data_quality_checks(con: duckdb.DuckDBPyConnection) -> DataQualityReport:
    total = _scalar(con, "SELECT count(*) FROM matches")
    findings = _impossible_values(con)
    findings.append(_duplicate_fixtures(con))
    findings.append(_season_match_count_anomalies(con))
    findings.append(_season_boundary_errors(con))
    return DataQualityReport(total_matches=total, findings=findings)


def render_markdown(report: DataQualityReport) -> str:
    lines = [
        "# Data quality report (P1-06)",
        "",
        f"Total matches loaded: {report.total_matches}",
        "",
        "| Check | Count | Examples |",
        "|---|---|---|",
    ]
    for finding in report.findings:
        examples = "; ".join(finding.examples) if finding.examples else "-"
        lines.append(f"| {finding.check} | {finding.count} | {examples} |")

    lines += ["", "## Notes", ""]
    flagged = [f for f in report.findings if f.count]
    if not flagged:
        lines.append("No anomalies found by any check.")
    else:
        for finding in flagged:
            lines.append(f"- **{finding.check}** ({finding.count} rows): {finding.description}")

    return "\n".join(lines) + "\n"
