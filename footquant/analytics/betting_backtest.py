"""Simulated betting backtest (P1-14): applies an edge threshold, sizes
with flat stakes and fractional Kelly, settles against the actual
result, and reports returns and maximum drawdown. Bookmakers take no
commission on a straight win/lose bet — unlike a Betfair-style exchange,
there's no post-settlement deduction to model, so returns are gross of
nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from footquant.analytics.staking import kelly_fraction


@dataclass(frozen=True)
class SimulatedBet:
    match_id: str
    model_probability: float
    price: float
    won: bool
    edge: float


@dataclass(frozen=True)
class BacktestResult:
    n_bets: int
    total_staked: float
    total_profit: float
    roi: float
    max_drawdown: float
    final_bankroll: float


def edge(model_probability: float, price: float) -> float:
    return model_probability * price - 1.0


def filter_by_edge(bets: list[SimulatedBet], min_edge: float) -> list[SimulatedBet]:
    return [bet for bet in bets if bet.edge >= min_edge]


def simulate_flat_stakes(bets: list[SimulatedBet], stake: float = 1.0) -> BacktestResult:
    bankroll = 0.0
    peak = 0.0
    max_drawdown = 0.0
    total_staked = 0.0
    for bet in bets:
        total_staked += stake
        profit = stake * (bet.price - 1.0) if bet.won else -stake
        bankroll += profit
        peak = max(peak, bankroll)
        max_drawdown = max(max_drawdown, peak - bankroll)
    return BacktestResult(
        n_bets=len(bets),
        total_staked=total_staked,
        total_profit=bankroll,
        roi=(bankroll / total_staked) if total_staked else 0.0,
        max_drawdown=max_drawdown,
        final_bankroll=bankroll,
    )


def simulate_kelly_stakes(
    bets: list[SimulatedBet], starting_bankroll: float = 100.0, kelly_multiplier: float = 0.25
) -> BacktestResult:
    bankroll = starting_bankroll
    peak = starting_bankroll
    max_drawdown = 0.0
    total_staked = 0.0
    for bet in bets:
        stake = (
            kelly_fraction(bet.model_probability, bet.price, fraction=kelly_multiplier) * bankroll
        )
        total_staked += stake
        profit = stake * (bet.price - 1.0) if bet.won else -stake
        bankroll += profit
        peak = max(peak, bankroll)
        max_drawdown = max(max_drawdown, peak - bankroll)
    return BacktestResult(
        n_bets=len(bets),
        total_staked=total_staked,
        total_profit=bankroll - starting_bankroll,
        roi=((bankroll - starting_bankroll) / total_staked) if total_staked else 0.0,
        max_drawdown=max_drawdown,
        final_bankroll=bankroll,
    )
