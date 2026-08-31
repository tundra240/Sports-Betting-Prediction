from __future__ import annotations

import pytest

from footquant.analytics.staking import kelly_fraction


def test_kelly_fraction_matches_hand_computation() -> None:
    # p=0.5, price=2.5 -> b=1.5, q=0.5, full kelly = (0.5*1.5-0.5)/1.5 = 0.1667
    # quarter kelly = 0.0417
    f = kelly_fraction(0.5, 2.5, fraction=0.25)
    assert f == pytest.approx((0.5 * 1.5 - 0.5) / 1.5 * 0.25)


def test_kelly_fraction_is_zero_with_no_edge() -> None:
    # Fair price for p=0.5 is 2.0; betting at exactly fair price has zero edge.
    f = kelly_fraction(0.5, 2.0, fraction=0.25)
    assert f == pytest.approx(0.0)


def test_kelly_fraction_never_negative_when_price_is_bad() -> None:
    # p=0.3 but price implies p=0.5 (price=2.0) -> negative edge, clamp to 0.
    f = kelly_fraction(0.3, 2.0, fraction=0.25)
    assert f == 0.0


def test_kelly_fraction_scales_with_the_multiplier() -> None:
    full = kelly_fraction(0.6, 2.0, fraction=1.0)
    quarter = kelly_fraction(0.6, 2.0, fraction=0.25)
    assert quarter == pytest.approx(full * 0.25)


def test_kelly_fraction_rejects_invalid_probability() -> None:
    with pytest.raises(ValueError, match="probability"):
        kelly_fraction(1.5, 2.0)
    with pytest.raises(ValueError, match="probability"):
        kelly_fraction(0.0, 2.0)


def test_kelly_fraction_rejects_invalid_price() -> None:
    with pytest.raises(ValueError, match="price"):
        kelly_fraction(0.5, 1.0)
