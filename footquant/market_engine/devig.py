"""Multiplicative de-vigging (P1-12): strips a bookmaker's built-in
margin from quoted decimal odds to recover its implied "true"
probabilities. This is the same math the roadmap's Module 4 needs for
live bookmaker prices later (P3-07) — de-vigging a set of simultaneous
prices doesn't care whether they're historical or live, so it lives here
rather than being duplicated once Module 4 starts.
"""

from __future__ import annotations


def multiplicative_devig(prices: dict[str, float]) -> dict[str, float]:
    """`prices` maps a selection name to its decimal odds (e.g.
    {"home": 2.5, "draw": 3.4, "away": 2.9}). Returns the de-vigged
    probabilities for the same keys, summing to 1.
    """
    if not prices:
        raise ValueError("prices must not be empty")
    if any(price <= 1.0 for price in prices.values()):
        raise ValueError(f"all prices must be > 1.0, got {prices}")

    implied = {selection: 1.0 / price for selection, price in prices.items()}
    overround = sum(implied.values())
    return {selection: q / overround for selection, q in implied.items()}
