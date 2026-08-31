from __future__ import annotations

import numpy as np
import pytest

from footquant.sim_engine.markets import both_teams_to_score, one_x_two, over_under


def _uniform_grid(n: int = 11) -> np.ndarray:
    grid = np.full((n, n), 1.0 / (n * n))
    return grid


def test_one_x_two_sums_to_one() -> None:
    grid = _uniform_grid()
    home, draw, away = one_x_two(grid)
    assert home + draw + away == pytest.approx(1.0)


def test_one_x_two_symmetric_grid_gives_equal_home_away() -> None:
    grid = _uniform_grid()
    home, _draw, away = one_x_two(grid)
    assert home == pytest.approx(away)


def test_one_x_two_all_home_wins() -> None:
    grid = np.zeros((3, 3))
    grid[1, 0] = 1.0  # home scores 1, away scores 0
    home, draw, away = one_x_two(grid)
    assert home == pytest.approx(1.0)
    assert draw == pytest.approx(0.0)
    assert away == pytest.approx(0.0)


def test_over_under_sums_to_one() -> None:
    grid = _uniform_grid()
    over, under = over_under(grid, line=2.5)
    assert over + under == pytest.approx(1.0)


def test_over_under_low_scoring_grid_favours_under() -> None:
    grid = np.zeros((5, 5))
    grid[0, 0] = 0.6  # 0-0
    grid[1, 0] = 0.4  # 1-0
    over, under = over_under(grid, line=2.5)
    assert under == pytest.approx(1.0)
    assert over == pytest.approx(0.0)


def test_both_teams_to_score_sums_to_one() -> None:
    grid = _uniform_grid()
    yes, no = both_teams_to_score(grid)
    assert yes + no == pytest.approx(1.0)


def test_both_teams_to_score_zero_when_one_side_always_blanks() -> None:
    grid = np.zeros((4, 4))
    grid[0, :] = 0.25  # home always scores 0
    yes, no = both_teams_to_score(grid)
    assert yes == pytest.approx(0.0)
    assert no == pytest.approx(1.0)
