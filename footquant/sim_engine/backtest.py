"""Walk-forward backtesting harness (P1-07): fits a model using only
matches strictly before the fixture being predicted, refitting once per
distinct date rather than once per match, since every match on the same
date shares the same "as of" information set.

Leakage isn't a bug you find by reading the code carefully later — it's
silent, it looks fine, and it quietly inflates a backtest's apparent
accuracy. `assert_no_leakage` is a runtime invariant, not just a
convention: `fit_as_of` calls it after filtering, so if a caller ever
passes in already-corrupted data (e.g. from a date column that got
shuffled or mis-joined upstream), the harness raises immediately instead
of producing a backtest that quietly cheated (see
tests/test_backtest.py's leakage test, which does exactly that on
purpose to prove the guard works).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, Generic, TypeVar

import polars as pl

Model = TypeVar("Model")


class LeakageError(Exception):
    """Raised when training data for an as-of-date fit contains a match
    on or after that date — i.e. the model would have seen the future.
    """


def assert_no_leakage(
    training_data: pl.DataFrame, as_of_date: date, date_column: str = "match_date"
) -> None:
    if training_data.height == 0:
        return
    max_date = training_data[date_column].max()
    if not isinstance(max_date, date):
        raise TypeError(f"{date_column!r} column did not yield a date value: {max_date!r}")
    if max_date >= as_of_date:
        raise LeakageError(
            f"training data contains a match on or after {as_of_date} — "
            "the model would have seen the future"
        )


def fit_as_of(
    matches: pl.DataFrame,
    as_of_date: date,
    fit_fn: Callable[[pl.DataFrame, date], Model],
    date_column: str = "match_date",
) -> Model:
    training_data = matches.filter(pl.col(date_column) < as_of_date)
    assert_no_leakage(training_data, as_of_date, date_column)
    return fit_fn(training_data, as_of_date)


@dataclass(frozen=True)
class WalkForwardPrediction(Generic[Model]):
    match_id: str
    as_of_date: date
    prediction: Any


def walk_forward(
    matches: pl.DataFrame,
    fit_fn: Callable[[pl.DataFrame, date], Model],
    predict_fn: Callable[[Model, dict[str, Any]], Any],
    date_column: str = "match_date",
) -> list[WalkForwardPrediction[Model]]:
    predictions: list[WalkForwardPrediction[Model]] = []
    for as_of_date in sorted(matches[date_column].unique().to_list()):
        model = fit_as_of(matches, as_of_date, fit_fn, date_column)
        day_matches = matches.filter(pl.col(date_column) == as_of_date)
        for row in day_matches.iter_rows(named=True):
            prediction = predict_fn(model, row)
            predictions.append(WalkForwardPrediction(row["match_id"], as_of_date, prediction))
    return predictions


def walk_forward_periodic(
    matches: pl.DataFrame,
    fit_fn: Callable[[pl.DataFrame, date], Model],
    predict_fn: Callable[[Model, dict[str, Any]], Any],
    period: str = "1w",
    date_column: str = "match_date",
) -> list[WalkForwardPrediction[Model]]:
    """Same idea as `walk_forward`, but refits once per calendar period
    (default weekly) instead of once per exact date — refitting daily
    across a multi-decade archive is thousands of MLE fits, most of them
    redundant since a team's rating barely moves day to day. This is
    *more* conservative on leakage than daily, not less: every match in
    a period is trained on data strictly before the period's start, so a
    Tuesday fixture doesn't get to see Monday's result within the same
    week either.
    """
    return walk_forward_periodic_evaluating_subset(
        matches, matches, fit_fn, predict_fn, period, date_column
    )


def walk_forward_periodic_evaluating_subset(
    full_history: pl.DataFrame,
    evaluation_targets: pl.DataFrame,
    fit_fn: Callable[[pl.DataFrame, date], Model],
    predict_fn: Callable[[Model, dict[str, Any]], Any],
    period: str = "1w",
    date_column: str = "match_date",
) -> list[WalkForwardPrediction[Model]]:
    """Like `walk_forward_periodic`, but fits on `full_history` while
    only generating predictions for rows in `evaluation_targets`.

    This matters whenever the matches worth *scoring* are a restricted
    subset of the matches worth *training on* — e.g. scoring only
    fixtures that have a betting-odds benchmark available excludes most
    of a club's real match history. Evaluating with `walk_forward_periodic`
    directly on that restricted subset would starve early periods of
    training data they should have had (the model would wrongly look
    uninformed right at the start of the evaluation window, not because
    it had no history, but because the harness couldn't see it).
    """
    predictions: list[WalkForwardPrediction[Model]] = []
    period_starts = evaluation_targets[date_column].dt.truncate(period).unique().sort()
    for period_start in period_starts.to_list():
        model = fit_as_of(full_history, period_start, fit_fn, date_column)
        period_matches = evaluation_targets.filter(
            pl.col(date_column).dt.truncate(period) == period_start
        )
        for row in period_matches.iter_rows(named=True):
            prediction = predict_fn(model, row)
            predictions.append(WalkForwardPrediction(row["match_id"], period_start, prediction))
    return predictions
