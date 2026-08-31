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
