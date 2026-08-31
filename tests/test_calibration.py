from __future__ import annotations

import math

import pytest

from footquant.analytics.calibration import brier_score, log_loss, reliability_curve


def test_log_loss_perfect_predictions_near_zero() -> None:
    loss = log_loss([0.999999, 0.999999], [1, 1])
    assert loss == pytest.approx(0.0, abs=1e-4)


def test_log_loss_matches_hand_computation() -> None:
    loss = log_loss([0.5, 0.5], [1, 1])
    assert loss == pytest.approx(-math.log(0.5))


def test_log_loss_penalises_confident_wrong_predictions_heavily() -> None:
    confident_right = log_loss([0.9], [1])
    confident_wrong = log_loss([0.1], [1])
    assert confident_wrong > confident_right


def test_log_loss_rejects_mismatched_lengths() -> None:
    with pytest.raises(ValueError, match="same length"):
        log_loss([0.5, 0.5], [1])


def test_brier_score_perfect_prediction_is_zero() -> None:
    score = brier_score([[1.0, 0.0, 0.0]], [[1, 0, 0]])
    assert score == pytest.approx(0.0)


def test_brier_score_matches_hand_computation() -> None:
    # (0.5-1)^2 + (0.3-0)^2 + (0.2-0)^2 = 0.25 + 0.09 + 0.04 = 0.38
    score = brier_score([[0.5, 0.3, 0.2]], [[1, 0, 0]])
    assert score == pytest.approx(0.38)


def test_brier_score_worse_prediction_scores_higher() -> None:
    good = brier_score([[0.8, 0.1, 0.1]], [[1, 0, 0]])
    bad = brier_score([[0.1, 0.1, 0.8]], [[1, 0, 0]])
    assert bad > good


def test_reliability_curve_perfect_calibration() -> None:
    # 10 predictions all at p=0.7, 7 of which occurred -> observed 0.7.
    probs = [0.7] * 10
    occurred = [True] * 7 + [False] * 3
    bins = reliability_curve(probs, occurred, n_bins=10)
    assert len(bins) == 1
    assert bins[0].mean_predicted_probability == pytest.approx(0.7)
    assert bins[0].observed_frequency == pytest.approx(0.7)


def test_reliability_curve_detects_overconfidence() -> None:
    # Predicts 0.9 but only occurs half the time -> badly miscalibrated.
    probs = [0.9] * 10
    occurred = [True] * 5 + [False] * 5
    bins = reliability_curve(probs, occurred, n_bins=10)
    assert bins[0].observed_frequency < bins[0].mean_predicted_probability


def test_reliability_curve_skips_empty_bins() -> None:
    bins = reliability_curve([0.05, 0.95], [True, False], n_bins=10)
    assert len(bins) == 2
