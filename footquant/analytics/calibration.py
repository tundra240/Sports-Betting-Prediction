"""Accuracy metrics (P1-13): log-loss, Brier score and reliability
curves. Model-agnostic — the same functions score the Poisson baseline's
1X2 probabilities and the de-vigged closing odds, on identical matches,
which is what makes the two comparable at all (P1-13's whole point).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


def log_loss(probabilities: list[float], outcomes: list[int], eps: float = 1e-15) -> float:
    """`probabilities[i]` is the predicted probability of the class that
    actually occurred for observation i (already picked out — this
    function doesn't care how many classes there were). `outcomes` is
    unused for the calculation but required so callers can't
    accidentally pass mismatched-length lists without a fast failure.
    """
    if len(probabilities) != len(outcomes):
        raise ValueError("probabilities and outcomes must be the same length")
    if not probabilities:
        raise ValueError("probabilities must not be empty")
    clipped = [min(max(p, eps), 1 - eps) for p in probabilities]
    return -sum(math.log(p) for p in clipped) / len(clipped)


def brier_score(predicted_probs: list[list[float]], actual_one_hot: list[list[int]]) -> float:
    """Multi-class Brier score: mean squared error between each match's
    full predicted probability vector (e.g. [p_home, p_draw, p_away])
    and the one-hot actual outcome vector, averaged over matches.
    """
    if len(predicted_probs) != len(actual_one_hot):
        raise ValueError("predicted_probs and actual_one_hot must be the same length")
    if not predicted_probs:
        raise ValueError("predicted_probs must not be empty")

    total = 0.0
    for probs, actual in zip(predicted_probs, actual_one_hot, strict=True):
        if len(probs) != len(actual):
            raise ValueError(
                f"probability vector length {len(probs)} != outcome length {len(actual)}"
            )
        total += sum((p - a) ** 2 for p, a in zip(probs, actual, strict=True))
    return total / len(predicted_probs)


@dataclass(frozen=True)
class ReliabilityBin:
    bin_lower: float
    bin_upper: float
    n_predictions: int
    mean_predicted_probability: float
    observed_frequency: float


def reliability_curve(
    probabilities: list[float], occurred: list[bool], n_bins: int = 10
) -> list[ReliabilityBin]:
    """Buckets predictions by predicted probability and compares the
    average predicted probability in each bucket to how often the event
    actually happened — the standard calibration-curve construction. A
    perfectly calibrated model has mean_predicted_probability ==
    observed_frequency in every bin.
    """
    if len(probabilities) != len(occurred):
        raise ValueError("probabilities and occurred must be the same length")

    bins: list[ReliabilityBin] = []
    edges = [i / n_bins for i in range(n_bins + 1)]
    for i in range(n_bins):
        lower, upper = edges[i], edges[i + 1]
        in_bin = [
            (p, o)
            for p, o in zip(probabilities, occurred, strict=True)
            if (lower <= p < upper) or (i == n_bins - 1 and p == upper)
        ]
        if not in_bin:
            continue
        mean_pred = sum(p for p, _ in in_bin) / len(in_bin)
        observed = sum(1 for _, o in in_bin if o) / len(in_bin)
        bins.append(ReliabilityBin(lower, upper, len(in_bin), mean_pred, observed))
    return bins
