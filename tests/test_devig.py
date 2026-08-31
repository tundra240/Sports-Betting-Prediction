from __future__ import annotations

import pytest

from footquant.market_engine.devig import multiplicative_devig


def test_devig_sums_to_one() -> None:
    probs = multiplicative_devig({"home": 2.5, "draw": 3.4, "away": 2.9})
    assert sum(probs.values()) == pytest.approx(1.0)


def test_devig_matches_hand_computed_example() -> None:
    # Implied: 1/2 = 0.5, 1/4 = 0.25, 1/4 = 0.25 -> overround 1.0 already
    # (a vig-free book), so de-vigged probabilities equal the implied ones.
    probs = multiplicative_devig({"home": 2.0, "draw": 4.0, "away": 4.0})
    assert probs["home"] == pytest.approx(0.5)
    assert probs["draw"] == pytest.approx(0.25)
    assert probs["away"] == pytest.approx(0.25)


def test_devig_strips_a_known_overround() -> None:
    # Implied sums to 1.1 (10% overround): 1/1.909..., etc. Use round
    # numbers: prices chosen so implied = 0.55, 0.30, 0.25 (sum 1.10).
    prices = {"home": 1 / 0.55, "draw": 1 / 0.30, "away": 1 / 0.25}
    probs = multiplicative_devig(prices)
    assert probs["home"] == pytest.approx(0.5)
    assert probs["draw"] == pytest.approx(0.30 / 1.10)
    assert probs["away"] == pytest.approx(0.25 / 1.10)


def test_devig_preserves_relative_ordering() -> None:
    probs = multiplicative_devig({"home": 1.5, "draw": 4.0, "away": 6.0})
    assert probs["home"] > probs["draw"] > probs["away"]


def test_devig_rejects_empty_prices() -> None:
    with pytest.raises(ValueError, match="empty"):
        multiplicative_devig({})


def test_devig_rejects_a_price_at_or_below_one() -> None:
    with pytest.raises(ValueError, match="> 1.0"):
        multiplicative_devig({"home": 1.0, "draw": 3.0, "away": 3.0})
