"""Score-grid to market-probability conversion (P1-10). Model-agnostic:
both the Phase 1 Poisson/Dixon-Coles model and the Phase 2 shot-based
Monte Carlo model produce a score grid, and this is how either one turns
into 1X2 and over/under probabilities — matching the markets the
archived CSVs actually carry closing odds for.
"""

from __future__ import annotations

import numpy as np


def one_x_two(score_grid: np.ndarray) -> tuple[float, float, float]:
    """score_grid[i, j] = P(home scores i, away scores j)."""
    home_win = float(np.tril(score_grid, k=-1).sum())
    draw = float(np.trace(score_grid))
    away_win = float(np.triu(score_grid, k=1).sum())
    return home_win, draw, away_win


def over_under(score_grid: np.ndarray, line: float = 2.5) -> tuple[float, float]:
    n = score_grid.shape[0]
    home_goals, away_goals = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    total_goals = home_goals + away_goals
    over = float(score_grid[total_goals > line].sum())
    under = float(score_grid[total_goals < line].sum())
    return over, under


def both_teams_to_score(score_grid: np.ndarray) -> tuple[float, float]:
    n = score_grid.shape[0]
    home_goals, away_goals = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    yes = float(score_grid[(home_goals > 0) & (away_goals > 0)].sum())
    return yes, 1.0 - yes
