from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from footquant.contracts.market import DeviggedMarket, EVSignal, OddsTick, Side


def test_odds_tick_round_trips_through_json() -> None:
    now = datetime.now(UTC)
    tick = OddsTick(
        source="betfair",
        market_id="1.234",
        selection_id="56789",
        side=Side.BACK,
        price=2.5,
        size_available=100.0,
        observed_at=now,
        received_at=now,
    )
    restored = OddsTick.model_validate_json(tick.model_dump_json())
    assert restored == tick


def test_odds_tick_rejects_received_before_observed() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError, match="received_at"):
        OddsTick(
            source="betfair",
            market_id="1.234",
            selection_id="56789",
            side=Side.BACK,
            price=2.5,
            size_available=100.0,
            observed_at=now,
            received_at=now - timedelta(seconds=5),
        )


def test_devigged_market_probabilities_must_sum_to_one() -> None:
    with pytest.raises(ValidationError, match="sum to"):
        DeviggedMarket(
            source="betfair",
            market_id="1.234",
            method="multiplicative",
            selection_probabilities={"home": 0.5, "draw": 0.5, "away": 0.5},
            computed_at=datetime.now(UTC),
        )


def test_devigged_market_valid_probabilities_round_trip() -> None:
    market = DeviggedMarket(
        source="betfair",
        market_id="1.234",
        method="multiplicative",
        selection_probabilities={"home": 0.45, "draw": 0.28, "away": 0.27},
        computed_at=datetime.now(UTC),
    )
    restored = DeviggedMarket.model_validate_json(market.model_dump_json())
    assert restored == market


def test_ev_signal_must_match_ev_formula() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError, match="does not match"):
        EVSignal(
            fixture_id="F1",
            market_id="1.234",
            selection_id="56789",
            model_probability=0.5,
            market_probability=0.45,
            available_price=2.5,
            ev=999.0,  # should be 0.5*2.5-1 = 0.25
            fired=True,
            odds_observed_at=now,
            sim_snapshot_at=now,
            evaluated_at=now,
        )


def test_ev_signal_round_trips_through_json() -> None:
    now = datetime.now(UTC)
    signal = EVSignal(
        fixture_id="F1",
        market_id="1.234",
        selection_id="56789",
        model_probability=0.5,
        market_probability=0.45,
        available_price=2.5,
        ev=0.25,
        fired=True,
        odds_observed_at=now,
        sim_snapshot_at=now,
        evaluated_at=now,
    )
    restored = EVSignal.model_validate_json(signal.model_dump_json())
    assert restored == signal
