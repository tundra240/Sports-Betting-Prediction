from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from footquant.sim_engine.backtest import LeakageError, assert_no_leakage, fit_as_of, walk_forward


def _matches() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "match_id": ["m1", "m2", "m3", "m4"],
            "match_date": [date(2024, 1, 1), date(2024, 1, 8), date(2024, 1, 8), date(2024, 1, 15)],
            "home_goals": [1, 2, 0, 3],
            "away_goals": [0, 2, 0, 1],
        }
    )


def test_assert_no_leakage_passes_for_strictly_prior_data() -> None:
    training = pl.DataFrame({"match_date": [date(2024, 1, 1), date(2024, 1, 8)]})
    assert_no_leakage(training, date(2024, 1, 15))  # should not raise


def test_assert_no_leakage_raises_when_shuffled_dates_include_the_as_of_date() -> None:
    # Simulates what a shuffled/mis-joined date column would produce: a
    # "training" set that includes a match on the very date being
    # predicted, or later.
    leaky_training = pl.DataFrame({"match_date": [date(2024, 1, 1), date(2024, 1, 15)]})
    with pytest.raises(LeakageError):
        assert_no_leakage(leaky_training, date(2024, 1, 15))


def test_assert_no_leakage_raises_for_a_future_date() -> None:
    leaky_training = pl.DataFrame({"match_date": [date(2024, 2, 1)]})
    with pytest.raises(LeakageError):
        assert_no_leakage(leaky_training, date(2024, 1, 15))


def test_fit_as_of_only_passes_strictly_prior_matches_to_fit_fn() -> None:
    matches = _matches()
    seen_dates: list[list[date]] = []

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> None:
        seen_dates.append(training["match_date"].to_list())

    fit_as_of(matches, date(2024, 1, 15), fit_fn)

    assert seen_dates == [[date(2024, 1, 1), date(2024, 1, 8), date(2024, 1, 8)]]


def test_walk_forward_refits_once_per_distinct_date_and_predicts_every_match_that_day() -> None:
    matches = _matches()
    fit_calls: list[int] = []

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> int:
        fit_calls.append(training.height)
        return training.height  # the "model" is just the training set size

    def predict_fn(model: int, row: dict[str, object]) -> int:
        return model

    predictions = walk_forward(matches, fit_fn, predict_fn)

    # 3 distinct dates -> 3 fits, even though there are 4 matches (two share a date).
    # Training sizes: nothing before Jan 1, m1 before Jan 8, m1+m2+m3 before Jan 15.
    assert fit_calls == [0, 1, 3]
    assert [p.match_id for p in predictions] == ["m1", "m2", "m3", "m4"]
    assert [p.prediction for p in predictions] == [0, 1, 1, 3]


def test_walk_forward_never_lets_a_model_see_its_own_or_a_future_match() -> None:
    matches = _matches()

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> list[date]:
        return training["match_date"].to_list()

    def predict_fn(model: list[date], row: dict[str, object]) -> bool:
        return all(d < row["match_date"] for d in model)  # type: ignore[operator]

    predictions = walk_forward(matches, fit_fn, predict_fn)

    assert all(p.prediction for p in predictions)
