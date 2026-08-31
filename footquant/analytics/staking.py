"""Stake sizing math, used here for the Phase 1 simulated betting
backtest (P1-14). `f* = (p*b - q)/b` is the same fractional-Kelly formula
Module 5's later stake guidance needs for real (roadmap 5a) — writing it
once here means that formula isn't duplicated when Phase 3 starts.
"""

from __future__ import annotations


def kelly_fraction(probability: float, price: float, fraction: float = 0.25) -> float:
    """Fractional Kelly stake as a proportion of bankroll. Never
    negative — a bet with no edge gets 0.0, not a short position.
    """
    if not (0.0 < probability < 1.0):
        raise ValueError(f"probability must be in (0, 1), got {probability}")
    if price <= 1.0:
        raise ValueError(f"price must be > 1.0, got {price}")
    b = price - 1.0
    q = 1.0 - probability
    full_kelly = (probability * b - q) / b
    return max(0.0, fraction * full_kelly)
