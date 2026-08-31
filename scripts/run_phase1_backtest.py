#!/usr/bin/env python3
"""Runs the Phase 1 evaluation: walk-forward Poisson/Dixon-Coles vs
de-vigged closing odds, on every match with a usable closing-price
benchmark (Pinnacle from 2012-13, market average from 2019-20).

Development/holdout split (P1-17): development is every eligible season
before 2024-25; holdout is 2024-25 and 2025-26 (the most recent complete
seasons), touched exactly once, after every hyperparameter/threshold
decision below was already fixed against development alone. The
in-progress 2026-27 season is excluded from both — it can't be fairly
evaluated with results still coming in.

Refits weekly (see sim_engine/backtest.py's walk_forward_periodic) for
tractability: ~560 distinct weeks over 14 seasons across 5 divisions,
versus ~2,600 distinct exact dates, at roughly 1.2s per fit either way.

Run scripts/load_matches.py, scripts/canonicalize_clubs.py and
scripts/devig_closing_odds.py first.

Usage:
    uv run python scripts/run_phase1_backtest.py
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from footquant.analytics.betting_backtest import (
    SimulatedBet,
    edge,
    filter_by_edge,
    simulate_flat_stakes,
    simulate_kelly_stakes,
)
from footquant.analytics.calibration import brier_score, log_loss, reliability_curve
from footquant.analytics.line_movement import moved_toward_selection
from footquant.config import Settings
from footquant.sim_engine.backtest import walk_forward_periodic_evaluating_subset
from footquant.sim_engine.data import load_matches_for_modelling
from footquant.sim_engine.markets import one_x_two
from footquant.sim_engine.poisson import (
    FittedPoissonModel,
    fit_poisson_dixon_coles,
    predict_score_grid,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_ROOT / "docs" / "reports" / "phase1_evaluation.md"

HALF_LIFE_DAYS = 180.0  # a tuning decision, fixed against development only — see P1-17 section
KELLY_MULTIPLIER = 0.25
EDGE_THRESHOLDS = (0.0, 0.02, 0.05)  # P1-16: sensitivity across thresholds
HOLDOUT_SEASONS = ("2425", "2526")
EXCLUDED_SEASONS = ("2627",)  # in progress, not fairly evaluable yet


def load_evaluation_matches(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    """Every match with club IDs resolved, its de-vigged closing
    benchmark, and the raw Pinnacle open/close prices needed for the
    betting backtest and line-movement analysis.
    """
    arrow = con.execute("""
        SELECT
            m.match_id, m.division, m.season, m.match_date,
            ha.club_id AS home_club_id, aa.club_id AS away_club_id,
            m.home_goals, m.away_goals, m.result,
            m.pinnacle_open_home, m.pinnacle_open_draw, m.pinnacle_open_away,
            m.pinnacle_close_home, m.pinnacle_close_draw, m.pinnacle_close_away,
            d.source AS devig_source,
            d.prob_home AS market_prob_home, d.prob_draw AS market_prob_draw,
            d.prob_away AS market_prob_away
        FROM matches m
        JOIN club_alias ha ON ha.raw_name = m.home_team
        JOIN club_alias aa ON aa.raw_name = m.away_team
        JOIN devigged_closing_odds d ON d.match_id = m.match_id
        ORDER BY m.match_date
    """).arrow()
    frame = pl.from_arrow(arrow)
    assert isinstance(frame, pl.DataFrame)
    return frame


@dataclass(frozen=True)
class MatchPrediction:
    match_id: str
    division: str
    season: str
    p_home: float
    p_draw: float
    p_away: float


def _predict(model: FittedPoissonModel, row: dict[str, Any]) -> MatchPrediction:
    grid = predict_score_grid(model, row["home_club_id"], row["away_club_id"], row["division"])
    p_home, p_draw, p_away = one_x_two(grid)
    return MatchPrediction(row["match_id"], row["division"], row["season"], p_home, p_draw, p_away)


def run_walk_forward(full_history: pl.DataFrame, evaluation_targets: pl.DataFrame) -> pl.DataFrame:
    """Fits on the *full* match archive (so a fixture right at the start
    of the evaluation window still has real prior history — see
    walk_forward_periodic_evaluating_subset's docstring for why scoring
    only odds-covered matches directly would starve early periods), but
    only predicts the odds-covered evaluation_targets.
    """
    predictions = walk_forward_periodic_evaluating_subset(
        full_history,
        evaluation_targets,
        fit_fn=lambda training, as_of: fit_poisson_dixon_coles(
            training, as_of, half_life_days=HALF_LIFE_DAYS
        ),
        predict_fn=_predict,
        period="1w",
    )
    return pl.DataFrame(
        {
            "match_id": [p.prediction.match_id for p in predictions],
            "model_prob_home": [p.prediction.p_home for p in predictions],
            "model_prob_draw": [p.prediction.p_draw for p in predictions],
            "model_prob_away": [p.prediction.p_away for p in predictions],
        }
    )


def _outcome_index(result: str) -> int:
    return {"H": 0, "D": 1, "A": 2}[result]


def accuracy_section(joined: pl.DataFrame, label: str) -> str:
    model_probs_at_outcome = []
    market_probs_at_outcome = []
    model_vectors = []
    market_vectors = []
    one_hot = []

    for row in joined.iter_rows(named=True):
        idx = _outcome_index(row["result"])
        mv = [row["model_prob_home"], row["model_prob_draw"], row["model_prob_away"]]
        kv = [row["market_prob_home"], row["market_prob_draw"], row["market_prob_away"]]
        model_probs_at_outcome.append(mv[idx])
        market_probs_at_outcome.append(kv[idx])
        model_vectors.append(mv)
        market_vectors.append(kv)
        oh = [0, 0, 0]
        oh[idx] = 1
        one_hot.append(oh)

    model_ll = log_loss(model_probs_at_outcome, [1] * len(model_probs_at_outcome))
    market_ll = log_loss(market_probs_at_outcome, [1] * len(market_probs_at_outcome))
    model_brier = brier_score(model_vectors, one_hot)
    market_brier = brier_score(market_vectors, one_hot)

    home_occurred = [row["result"] == "H" for row in joined.iter_rows(named=True)]
    model_home_probs = joined["model_prob_home"].to_list()
    market_home_probs = joined["market_prob_home"].to_list()
    model_reliability = reliability_curve(model_home_probs, home_occurred, n_bins=5)
    market_reliability = reliability_curve(market_home_probs, home_occurred, n_bins=5)

    lines = [
        f"### {label}: accuracy (P1-13)",
        "",
        f"n = {joined.height} matches",
        "",
        "| Metric | Model | Closing odds | Model beats market? |",
        "|---|---|---|---|",
        (
            f"| Log-loss (lower is better) | {model_ll:.4f} | {market_ll:.4f} | "
            f"{'yes' if model_ll < market_ll else 'no'} |"
        ),
        (
            f"| Brier score (lower is better) | {model_brier:.4f} | {market_brier:.4f} | "
            f"{'yes' if model_brier < market_brier else 'no'} |"
        ),
        "",
        "Reliability curve, home-win probability, model vs market (5 bins):",
        "",
        "| Bin | Model: mean pred / observed | Market: mean pred / observed |",
        "|---|---|---|",
    ]
    for i in range(5):
        m = next((b for b in model_reliability if b.bin_lower == i / 5), None)
        k = next((b for b in market_reliability if b.bin_lower == i / 5), None)
        m_cell = f"{m.mean_predicted_probability:.2f} / {m.observed_frequency:.2f}" if m else "-"
        k_cell = f"{k.mean_predicted_probability:.2f} / {k.observed_frequency:.2f}" if k else "-"
        lines.append(f"| {i / 5:.1f}-{(i + 1) / 5:.1f} | {m_cell} | {k_cell} |")
    lines.append("")
    return "\n".join(lines)


def _build_bets(joined: pl.DataFrame) -> list[SimulatedBet]:
    bets = []
    for row in joined.iter_rows(named=True):
        if row["pinnacle_close_home"] is None:
            continue  # betting backtest uses the raw Pinnacle closing price only
        probs = (row["model_prob_home"], row["model_prob_draw"], row["model_prob_away"])
        if any(not (0.0 < p < 1.0) for p in probs):
            # A degenerate fit (e.g. too little weighted history for a
            # given as-of date) can occasionally produce a probability
            # at or past the [0, 1] boundary; skip rather than let it
            # crash Kelly sizing or silently distort the backtest.
            continue
        candidates = [
            ("H", row["model_prob_home"], row["pinnacle_close_home"]),
            ("D", row["model_prob_draw"], row["pinnacle_close_draw"]),
            ("A", row["model_prob_away"], row["pinnacle_close_away"]),
        ]
        best = max(candidates, key=lambda c: edge(c[1], c[2]))
        selection, prob, price = best
        bets.append(
            SimulatedBet(
                match_id=row["match_id"],
                model_probability=prob,
                price=price,
                won=row["result"] == selection,
                edge=edge(prob, price),
            )
        )
    return bets


def betting_backtest_section(joined: pl.DataFrame, label: str) -> str:
    all_bets = _build_bets(joined)
    lines = [f"### {label}: betting backtest (P1-14) and threshold sensitivity (P1-16)", ""]
    lines.append(
        "| Edge threshold | Bets | Flat-stake ROI | Flat max drawdown | Kelly final bankroll | Kelly max drawdown |"
    )
    lines.append("|---|---|---|---|---|---|")
    for threshold in EDGE_THRESHOLDS:
        qualifying = filter_by_edge(all_bets, threshold)
        flat = simulate_flat_stakes(qualifying, stake=1.0)
        kelly = simulate_kelly_stakes(
            qualifying, starting_bankroll=100.0, kelly_multiplier=KELLY_MULTIPLIER
        )
        lines.append(
            f"| {threshold:.0%} | {flat.n_bets} | {flat.roi:+.2%} | {flat.max_drawdown:.2f} "
            f"units | {kelly.final_bankroll:.2f} | {kelly.max_drawdown:.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def division_breakdown_section(joined: pl.DataFrame, label: str, min_edge: float) -> str:
    lines = [f"### {label}: division breakdown at {min_edge:.0%} edge threshold (P1-16)", ""]
    lines.append("| Division | Bets | Flat-stake ROI | Model log-loss | Market log-loss |")
    lines.append("|---|---|---|---|---|")
    for division in sorted(joined["division"].unique().to_list()):
        sub = joined.filter(pl.col("division") == division)
        bets = filter_by_edge(_build_bets(sub), min_edge)
        flat = simulate_flat_stakes(bets, stake=1.0)
        model_probs = [
            [r["model_prob_home"], r["model_prob_draw"], r["model_prob_away"]][
                _outcome_index(r["result"])
            ]
            for r in sub.iter_rows(named=True)
        ]
        market_probs = [
            [r["market_prob_home"], r["market_prob_draw"], r["market_prob_away"]][
                _outcome_index(r["result"])
            ]
            for r in sub.iter_rows(named=True)
        ]
        model_ll = log_loss(model_probs, [1] * len(model_probs))
        market_ll = log_loss(market_probs, [1] * len(market_probs))
        lines.append(
            f"| {division} | {flat.n_bets} | {flat.roi:+.2%} | {model_ll:.4f} | {market_ll:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def line_movement_section(joined: pl.DataFrame, label: str, min_edge: float) -> str:
    bets = filter_by_edge(_build_bets(joined), min_edge)
    bet_ids = {b.match_id for b in bets}
    pinnacle_rows = joined.filter(
        pl.col("match_id").is_in(bet_ids) & pl.col("pinnacle_open_home").is_not_null()
    )

    moved_toward = 0
    total = 0
    for row in pinnacle_rows.iter_rows(named=True):
        bet = next(b for b in bets if b.match_id == row["match_id"])
        # Recover which selection was bet by matching its price back to
        # the corresponding open/close pair.
        for open_col, close_col in [
            ("pinnacle_open_home", "pinnacle_close_home"),
            ("pinnacle_open_draw", "pinnacle_close_draw"),
            ("pinnacle_open_away", "pinnacle_close_away"),
        ]:
            if row[close_col] == bet.price:
                total += 1
                if moved_toward_selection(row[open_col], row[close_col]):
                    moved_toward += 1
                break

    pct = (moved_toward / total) if total else 0.0
    return (
        f"### {label}: line movement (P1-15, Pinnacle-sourced bets only)\n\n"
        f"Of {total} flagged bets (edge >= {min_edge:.0%}) with a Pinnacle open price available, "
        f"the closing price moved toward the selection in {moved_toward} ({pct:.1%}) — "
        "reported separately from profit, as a closing-line-value proxy ahead of real "
        "exchange-based CLV in Phase 3.\n"
    )


def _drop_degenerate_predictions(joined: pl.DataFrame) -> pl.DataFrame:
    """Occasionally a fit at a given as-of date has too little weighted
    history to identify one team's parameters well, producing a
    probability at or past the [0, 1] boundary (including NaN from a
    score grid that summed to ~0). Dropped rather than silently
    distorting log-loss/Brier or crashing Kelly sizing — see
    _build_bets' matching guard for the betting-backtest side.
    """
    return joined.filter(
        (pl.col("model_prob_home") > 0.0)
        & (pl.col("model_prob_home") < 1.0)
        & (pl.col("model_prob_draw") > 0.0)
        & (pl.col("model_prob_draw") < 1.0)
        & (pl.col("model_prob_away") > 0.0)
        & (pl.col("model_prob_away") < 1.0)
    )


def main() -> int:
    settings = Settings()
    con = duckdb.connect(str(settings.core_duckdb_path))
    try:
        all_matches = load_evaluation_matches(con)
        full_history = load_matches_for_modelling(con)
    finally:
        con.close()

    all_matches = all_matches.filter(~pl.col("season").is_in(EXCLUDED_SEASONS))
    development = all_matches.filter(~pl.col("season").is_in(HOLDOUT_SEASONS))
    holdout = all_matches.filter(pl.col("season").is_in(HOLDOUT_SEASONS))

    print(
        f"Development: {development.height} matches, "
        f"seasons {sorted(development['season'].unique().to_list())}"
    )
    print(
        f"Holdout: {holdout.height} matches, seasons {sorted(holdout['season'].unique().to_list())}"
    )

    report_sections = []

    # One combined walk-forward pass over the whole eligible window: every
    # fit uses the full historical archive (full_history), regardless of
    # whether the match being scored that week falls in development or
    # holdout — see run_walk_forward's docstring for why scoring only the
    # odds-covered subset directly would starve early periods.
    t0 = time.time()
    print("Running walk-forward (weekly refits) across the full eligible window...")
    predictions = run_walk_forward(full_history, all_matches)
    all_joined = _drop_degenerate_predictions(
        all_matches.join(predictions, on="match_id", how="inner")
    )
    print(f"  done in {time.time() - t0:.0f}s, {all_joined.height} matches predicted")

    dev_joined = all_joined.filter(~pl.col("season").is_in(HOLDOUT_SEASONS))
    holdout_joined = all_joined.filter(pl.col("season").is_in(HOLDOUT_SEASONS))

    report_sections.append(accuracy_section(dev_joined, "Development"))
    report_sections.append(betting_backtest_section(dev_joined, "Development"))
    report_sections.append(division_breakdown_section(dev_joined, "Development", min_edge=0.02))
    report_sections.append(line_movement_section(dev_joined, "Development", min_edge=0.02))

    report_sections.append(accuracy_section(holdout_joined, "Holdout (2024-25 & 2025-26)"))
    report_sections.append(betting_backtest_section(holdout_joined, "Holdout (2024-25 & 2025-26)"))
    report_sections.append(
        division_breakdown_section(holdout_joined, "Holdout (2024-25 & 2025-26)", min_edge=0.02)
    )
    report_sections.append(
        line_movement_section(holdout_joined, "Holdout (2024-25 & 2025-26)", min_edge=0.02)
    )

    dev_seasons = development["season"].unique().to_list()
    header = (
        "# Phase 1 evaluation: walk-forward Poisson/Dixon-Coles vs closing odds\n\n"
        f"Development: {dev_joined.height} matches ({min(dev_seasons)}-{max(dev_seasons)}). "
        f"Holdout: {holdout_joined.height} matches (2024-25, 2025-26), evaluated once.\n\n"
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(header + "\n".join(report_sections), encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
