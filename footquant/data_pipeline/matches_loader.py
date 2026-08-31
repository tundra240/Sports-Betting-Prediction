"""Loads the football-data.co.uk CSV archive into the `matches` table
(P1-02). Reads every column as text first, since the source's own
formatting is inconsistent across three decades (two-digit vs four-digit
years, blank cells, columns that only exist in some eras), then applies
explicit, defensive type coercion rather than trusting one schema
inference pass across 137 differently-shaped files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import polars as pl

_INT_COLUMNS = [
    ("FTHG", "home_goals"),
    ("FTAG", "away_goals"),
    ("HTHG", "ht_home_goals"),
    ("HTAG", "ht_away_goals"),
    ("HS", "home_shots"),
    ("AS", "away_shots"),
    ("HST", "home_shots_on_target"),
    ("AST", "away_shots_on_target"),
    ("HF", "home_fouls"),
    ("AF", "away_fouls"),
    ("HC", "home_corners"),
    ("AC", "away_corners"),
    ("HY", "home_yellow"),
    ("AY", "away_yellow"),
    ("HR", "home_red"),
    ("AR", "away_red"),
]

_FLOAT_COLUMNS = [
    ("B365H", "bet365_home"),
    ("B365D", "bet365_draw"),
    ("B365A", "bet365_away"),
    ("WHH", "william_hill_home"),
    ("WHD", "william_hill_draw"),
    ("WHA", "william_hill_away"),
    ("PSH", "pinnacle_open_home"),
    ("PSD", "pinnacle_open_draw"),
    ("PSA", "pinnacle_open_away"),
    ("PSCH", "pinnacle_close_home"),
    ("PSCD", "pinnacle_close_draw"),
    ("PSCA", "pinnacle_close_away"),
    ("AvgCH", "market_avg_close_home"),
    ("AvgCD", "market_avg_close_draw"),
    ("AvgCA", "market_avg_close_away"),
    ("AvgC>2.5", "market_avg_close_over_2_5"),
    ("AvgC<2.5", "market_avg_close_under_2_5"),
    ("BbAvH", "legacy_market_avg_home"),
    ("BbAvD", "legacy_market_avg_draw"),
    ("BbAvA", "legacy_market_avg_away"),
    ("BbAv>2.5", "legacy_market_avg_over_2_5"),
    ("BbAv<2.5", "legacy_market_avg_under_2_5"),
]

_STR_COLUMNS = [
    ("Time", "kickoff_time"),
    ("HomeTeam", "home_team"),
    ("AwayTeam", "away_team"),
    ("FTR", "result"),
    ("HTR", "ht_result"),
    ("Referee", "referee"),
]

_OUTPUT_COLUMNS = (
    ["match_id", "division", "season", "match_date"]
    + [out for _, out in _STR_COLUMNS]
    + [out for _, out in _INT_COLUMNS]
    + [out for _, out in _FLOAT_COLUMNS]
    + ["source_file"]
)


def _blank_to_null(expr: pl.Expr) -> pl.Expr:
    stripped = expr.str.strip_chars()
    return pl.when(stripped == "").then(None).otherwise(stripped)


def _parse_date_column(raw: pl.Expr) -> pl.Expr:
    """Parses football-data's Date column: dd/mm/yy in older files, dd/mm/
    yyyy in newer ones, never mixed within one file. Polars' %Y strptime
    is lenient enough to accept a 2-digit year literally (as year 98, not
    1998), so the two formats can't just be tried-and-coalesced — the
    year substring's length is checked explicitly instead.
    """
    day = raw.str.slice(0, 2)
    month = raw.str.slice(3, 2)
    year_part = raw.str.slice(6)
    year_as_int = year_part.cast(pl.Int32, strict=False)
    year_full = (
        pl.when(year_part.str.len_chars() == 4)
        .then(year_part)
        .when(year_as_int >= 50)
        .then(pl.lit("19") + year_part)
        .otherwise(pl.lit("20") + year_part)
    )
    return pl.concat_str([year_full, month, day], separator="-").str.strptime(
        pl.Date, format="%Y-%m-%d", strict=False
    )


def _read_one_csv(path: Path, division: str, season: str) -> pl.DataFrame:
    # The source exports from Windows/Excel tooling, not UTF-8 — team
    # names with a "smart quote" (e.g. King's Lynn) decode to mojibake
    # under utf8-lossy but correctly under the encoding they actually are.
    raw = pl.read_csv(
        path, infer_schema_length=0, truncate_ragged_lines=True, encoding="windows-1252"
    )
    raw = raw.rename({c: c.strip() for c in raw.columns})

    def col(name: str) -> pl.Expr:
        if name in raw.columns:
            return _blank_to_null(pl.col(name))
        return pl.lit(None, dtype=pl.Utf8)

    exprs: list[pl.Expr] = [
        pl.lit(division).alias("division"),
        pl.lit(season).alias("season"),
        _parse_date_column(col("Date")).alias("match_date"),
    ]
    exprs += [col(csv_name).alias(out_name) for csv_name, out_name in _STR_COLUMNS]
    exprs += [
        col(csv_name).cast(pl.Int64, strict=False).alias(out_name)
        for csv_name, out_name in _INT_COLUMNS
    ]
    exprs += [
        col(csv_name).cast(pl.Float64, strict=False).alias(out_name)
        for csv_name, out_name in _FLOAT_COLUMNS
    ]
    exprs.append(pl.lit(str(path)).alias("source_file"))

    frame = raw.select(exprs)
    match_id = pl.concat_str(
        [
            pl.col("division"),
            pl.col("season"),
            pl.col("match_date").cast(pl.Utf8),
            pl.col("home_team"),
            pl.col("away_team"),
        ],
        separator="-",
    )
    return frame.with_columns(match_id.alias("match_id"))


@dataclass(frozen=True)
class LoadReport:
    files_loaded: int
    rows_read: int
    rows_skipped_incomplete: int
    rows_deduplicated: int
    rows_loaded: int


def load_archive(con: duckdb.DuckDBPyConnection, data_dir: Path) -> LoadReport:
    """Loads every archived CSV under data_dir/raw/*/*.csv into `matches`.
    Replaces the table's contents each run — this is a batch reload of a
    static archive, not an incremental upsert (see the deferred live-
    ingestion note in the roadmap for when that's needed).
    """
    csv_paths = sorted((data_dir / "raw").glob("*/*.csv"))
    frames = [_read_one_csv(path, path.parent.name, path.stem) for path in csv_paths]

    if not frames:
        return LoadReport(0, 0, 0, 0, 0)

    combined = pl.concat(frames, how="diagonal_relaxed")
    rows_read = combined.height

    complete = combined.filter(
        pl.col("home_goals").is_not_null()
        & pl.col("away_goals").is_not_null()
        & pl.col("result").is_not_null()
        & pl.col("match_date").is_not_null()
        & pl.col("home_team").is_not_null()
        & pl.col("away_team").is_not_null()
    )
    skipped_incomplete = rows_read - complete.height

    deduplicated = complete.unique(subset=["match_id"], keep="first")
    rows_deduplicated = complete.height - deduplicated.height

    output = deduplicated.select(_OUTPUT_COLUMNS)

    con.execute("DELETE FROM matches")
    con.register("combined_matches", output)
    columns_sql = ", ".join(_OUTPUT_COLUMNS)
    con.execute(f"INSERT INTO matches ({columns_sql}) SELECT {columns_sql} FROM combined_matches")
    con.unregister("combined_matches")

    return LoadReport(
        files_loaded=len(csv_paths),
        rows_read=rows_read,
        rows_skipped_incomplete=skipped_incomplete,
        rows_deduplicated=rows_deduplicated,
        rows_loaded=output.height,
    )
