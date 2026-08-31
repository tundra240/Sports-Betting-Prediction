from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from footquant.sim_engine.backtest import (
    LeakageError,
    assert_no_leakage,
    fit_as_of,
    walk_forward,
    walk_forward_periodic,
    walk_forward_periodic_evaluating_subset,
)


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


def _matches_within_one_week() -> pl.DataFrame:
    # Monday and Thursday of the same ISO week, plus one match the following week.
    return pl.DataFrame(
        {
            "match_id": ["mon", "thu", "next_week"],
            "match_date": [date(2024, 1, 1), date(2024, 1, 4), date(2024, 1, 8)],
            "home_goals": [1, 2, 0],
            "away_goals": [0, 2, 0],
        }
    )


def test_walk_forward_periodic_refits_once_per_week_not_per_match() -> None:
    matches = _matches_within_one_week()
    fit_calls: list[date] = []

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> date:
        fit_calls.append(as_of_date)
        return as_of_date

    def predict_fn(model: date, row: dict[str, object]) -> date:
        return model

    predictions = walk_forward_periodic(matches, fit_fn, predict_fn, period="1w")

    # Two distinct weeks -> two fits, even though "mon" and "thu" are
    # different dates.
    assert fit_calls == [date(2024, 1, 1), date(2024, 1, 8)]
    assert {p.match_id: p.prediction for p in predictions} == {
        "mon": date(2024, 1, 1),
        "thu": date(2024, 1, 1),
        "next_week": date(2024, 1, 8),
    }


def test_walk_forward_periodic_does_not_leak_within_the_same_week() -> None:
    # "thu" must not see "mon"'s result, even though they're in the same
    # training week and daily walk_forward would allow it.
    matches = _matches_within_one_week()

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> list[str]:
        return training["match_id"].to_list()

    def predict_fn(model: list[str], row: dict[str, object]) -> list[str]:
        return model

    predictions = walk_forward_periodic(matches, fit_fn, predict_fn, period="1w")

    thu_prediction = next(p for p in predictions if p.match_id == "thu")
    assert "mon" not in thu_prediction.prediction


def test_walk_forward_periodic_evaluating_subset_uses_full_history_for_training() -> None:
    # Full history goes back further than the evaluation subset — a
    # match at the very start of the evaluation window should still see
    # that earlier history, not just whatever's inside the subset.
    full_history = pl.DataFrame(
        {
            "match_id": ["old1", "old2", "eval1", "eval2"],
            "match_date": [date(2020, 1, 1), date(2020, 6, 1), date(2024, 1, 1), date(2024, 1, 8)],
            "home_goals": [1, 2, 0, 3],
            "away_goals": [0, 1, 0, 1],
        }
    )
    evaluation_targets = full_history.filter(pl.col("match_id").is_in(["eval1", "eval2"]))

    seen_training_sizes: list[int] = []

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> int:
        seen_training_sizes.append(training.height)
        return training.height

    def predict_fn(model: int, row: dict[str, object]) -> int:
        return model

    predictions = walk_forward_periodic_evaluating_subset(
        full_history, evaluation_targets, fit_fn, predict_fn, period="1w"
    )

    # eval1's fit must see both "old" matches from 2020, not zero — that's
    # exactly the bug this function exists to avoid.
    assert seen_training_sizes[0] == 2
    assert [p.match_id for p in predictions] == ["eval1", "eval2"]


def test_walk_forward_periodic_evaluating_subset_only_predicts_target_rows() -> None:
    full_history = pl.DataFrame(
        {
            "match_id": ["a", "b", "c"],
            "match_date": [date(2024, 1, 1), date(2024, 1, 1), date(2024, 1, 1)],
            "home_goals": [1, 2, 0],
            "away_goals": [0, 1, 0],
        }
    )
    evaluation_targets = full_history.filter(pl.col("match_id") == "b")

    def fit_fn(training: pl.DataFrame, as_of_date: date) -> None:
        return None

    def predict_fn(model: None, row: dict[str, object]) -> str:
        return str(row["match_id"])

    predictions = walk_forward_periodic_evaluating_subset(
        full_history, evaluation_targets, fit_fn, predict_fn, period="1w"
    )

    assert [p.match_id for p in predictions] == ["b"]
