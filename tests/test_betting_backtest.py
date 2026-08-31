from __future__ import annotations

import pytest

from footquant.analytics.betting_backtest import (
    SimulatedBet,
    edge,
    filter_by_edge,
    simulate_flat_stakes,
    simulate_kelly_stakes,
)


def _bet(model_probability: float, price: float, won: bool) -> SimulatedBet:
    return SimulatedBet(
        match_id="m",
        model_probability=model_probability,
        price=price,
        won=won,
        edge=edge(model_probability, price),
    )


def test_edge_formula() -> None:
    assert edge(0.5, 2.5) == pytest.approx(0.25)
    assert edge(0.4, 2.0) == pytest.approx(-0.2)


def test_filter_by_edge_keeps_only_qualifying_bets() -> None:
    bets = [_bet(0.5, 2.5, True), _bet(0.3, 2.0, False)]  # edges: 0.25, -0.4
    filtered = filter_by_edge(bets, min_edge=0.03)
    assert [b.match_id for b in filtered] == ["m"]
    assert len(filtered) == 1


def test_simulate_flat_stakes_all_wins() -> None:
    bets = [_bet(0.6, 2.0, True), _bet(0.6, 2.0, True)]
    result = simulate_flat_stakes(bets, stake=1.0)
    assert result.n_bets == 2
    assert result.total_staked == pytest.approx(2.0)
    assert result.total_profit == pytest.approx(2.0)  # each win nets +1
    assert result.max_drawdown == pytest.approx(0.0)


def test_simulate_flat_stakes_all_losses_tracks_drawdown() -> None:
    bets = [_bet(0.6, 2.0, False), _bet(0.6, 2.0, False)]
    result = simulate_flat_stakes(bets, stake=1.0)
    assert result.total_profit == pytest.approx(-2.0)
    assert result.max_drawdown == pytest.approx(2.0)
    assert result.roi == pytest.approx(-1.0)


def test_simulate_flat_stakes_empty_list() -> None:
    result = simulate_flat_stakes([])
    assert result.n_bets == 0
    assert result.roi == 0.0


def test_simulate_kelly_stakes_grows_bankroll_on_a_winning_edge() -> None:
    bets = [_bet(0.6, 2.0, True) for _ in range(5)]
    result = simulate_kelly_stakes(bets, starting_bankroll=100.0, kelly_multiplier=0.25)
    assert result.final_bankroll > 100.0
    assert result.n_bets == 5


def test_simulate_kelly_stakes_never_stakes_on_a_no_edge_bet() -> None:
    # Fair price for p=0.5 is exactly 2.0 -> zero stake every time.
    bets = [_bet(0.5, 2.0, True), _bet(0.5, 2.0, False)]
    result = simulate_kelly_stakes(bets, starting_bankroll=100.0)
    assert result.total_staked == pytest.approx(0.0)
    assert result.final_bankroll == pytest.approx(100.0)
