from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from footquant.sim_engine.markets import one_x_two
from footquant.sim_engine.poisson import (
    dixon_coles_tau,
    fit_poisson_dixon_coles,
    predict_score_grid,
)


def test_dixon_coles_tau_matches_known_formula() -> None:
    lam, mu, rho = np.array([1.4]), np.array([1.1]), 0.1
    x0, y0 = np.array([0.0]), np.array([0.0])
    x1, y1 = np.array([1.0]), np.array([1.0])
    x01, y01 = np.array([0.0]), np.array([1.0])

    assert dixon_coles_tau(x0, y0, lam, mu, rho)[0] == pytest.approx(1 - lam[0] * mu[0] * rho)
    assert dixon_coles_tau(x1, y1, lam, mu, rho)[0] == pytest.approx(1 - rho)
    assert dixon_coles_tau(x01, y01, lam, mu, rho)[0] == pytest.approx(1 + lam[0] * rho)


def test_dixon_coles_tau_is_one_away_from_the_four_low_scores() -> None:
    lam, mu = np.array([1.4]), np.array([1.1])
    assert dixon_coles_tau(np.array([2.0]), np.array([2.0]), lam, mu, 0.15)[0] == pytest.approx(1.0)
    assert dixon_coles_tau(np.array([3.0]), np.array([0.0]), lam, mu, 0.15)[0] == pytest.approx(1.0)


def _synthetic_league(
    strong_rate: float, weak_rate: float, n_rounds: int, start: date, seed: int = 0
) -> tuple[pl.DataFrame, date]:
    """Four clubs, round-robin repeated n_rounds times, one match per
    week per fixture. "strong" scores a lot and concedes little; "weak"
    is the mirror image; "mid1"/"mid2" are average both ways. Returns the
    frame plus the day after the last match, ready to use as an as_of
    date without deriving it back out of the frame.
    """
    rng = np.random.default_rng(seed)
    attack_rate = {"strong": strong_rate, "mid1": 1.0, "mid2": 1.0, "weak": weak_rate}
    defence_rate = {"strong": weak_rate, "mid1": 1.0, "mid2": 1.0, "weak": strong_rate}
    clubs = list(attack_rate)

    rows = []
    match_date = start
    match_id = 0
    for _ in range(n_rounds):
        for home in clubs:
            for away in clubs:
                if home == away:
                    continue
                lam = attack_rate[home] * defence_rate[away]
                mu = attack_rate[away] * defence_rate[home]
                rows.append(
                    {
                        "match_id": f"m{match_id}",
                        "division": "E0",
                        "match_date": match_date,
                        "home_club_id": home,
                        "away_club_id": away,
                        "home_goals": int(rng.poisson(lam)),
                        "away_goals": int(rng.poisson(mu)),
                    }
                )
                match_id += 1
                match_date += timedelta(days=1)
    return pl.DataFrame(rows), match_date


def test_fit_recovers_relative_attack_and_defence_strength() -> None:
    matches, as_of = _synthetic_league(
        strong_rate=2.2, weak_rate=0.5, n_rounds=15, start=date(2023, 1, 1)
    )

    model = fit_poisson_dixon_coles(matches, as_of, half_life_days=10_000)

    assert model.attack["strong"] > model.attack["mid1"] > model.attack["weak"]
    # Lower defence value = concedes fewer goals = better defence.
    assert model.defence["strong"] < model.defence["mid1"] < model.defence["weak"]


def test_predict_score_grid_sums_to_one_and_favours_the_stronger_team() -> None:
    matches, as_of = _synthetic_league(
        strong_rate=2.2, weak_rate=0.5, n_rounds=15, start=date(2023, 1, 1)
    )
    model = fit_poisson_dixon_coles(matches, as_of, half_life_days=10_000)

    grid = predict_score_grid(model, "strong", "weak", "E0")
    assert grid.sum() == pytest.approx(1.0)

    home_win, _draw, away_win = one_x_two(grid)
    assert home_win > away_win
    assert home_win > 0.5


def test_unrated_club_defaults_to_league_average_strength() -> None:
    matches, as_of = _synthetic_league(
        strong_rate=2.2, weak_rate=0.5, n_rounds=15, start=date(2023, 1, 1)
    )
    model = fit_poisson_dixon_coles(matches, as_of, half_life_days=10_000)

    attack, defence = model.team_strength("never_seen_before")
    assert attack == 1.0
    assert defence == 1.0


def test_promoted_team_keeps_its_prior_division_strength() -> None:
    """P1-11: a club's rating is keyed by club_id, not (club_id, division),
    so promotion doesn't reset it to league average.
    """
    # "riser" plays only in E1, is clearly the best team there, then
    # "moves up" to E0 with no E0 history at all yet.
    rng = np.random.default_rng(1)
    rows = []
    match_date = date(2023, 1, 1)
    e1_clubs = ["riser", "e1_mid1", "e1_mid2", "e1_weak"]
    attack_rate = {"riser": 2.5, "e1_mid1": 1.0, "e1_mid2": 1.0, "e1_weak": 0.6}
    for i in range(30):
        home, away = e1_clubs[i % 4], e1_clubs[(i + 1) % 4]
        rows.append(
            {
                "match_id": f"e1-{i}",
                "division": "E1",
                "match_date": match_date,
                "home_club_id": home,
                "away_club_id": away,
                "home_goals": int(rng.poisson(attack_rate[home])),
                "away_goals": int(rng.poisson(attack_rate[away])),
            }
        )
        match_date += timedelta(days=3)

    matches = pl.DataFrame(rows)
    as_of = match_date  # one day past the last match generated above
    model = fit_poisson_dixon_coles(matches, as_of, half_life_days=10_000)

    riser_attack, _ = model.team_strength("riser")
    # A promoted team with a strong prior-division record should be
    # rated well above league average (1.0) and above its former rivals
    # — not silently reset just because it's now in a new division.
    e1_mid_attack, _ = model.team_strength("e1_mid1")
    assert riser_attack > 1.0
    assert riser_attack > e1_mid_attack

    # Predicting its first E0 fixture uses that carried-over rating, not
    # a blank league-average default.
    grid_with_history = predict_score_grid(model, "riser", "e1_mid1", "E0")
    home_win, _, _ = one_x_two(grid_with_history)
    assert home_win > 1 / 3  # better than a "no information" three-way split


def test_zero_matches_fits_a_degenerate_league_average_model() -> None:
    matches = pl.DataFrame(
        {
            "match_id": [],
            "division": [],
            "match_date": [],
            "home_club_id": [],
            "away_club_id": [],
            "home_goals": [],
            "away_goals": [],
        },
        schema={
            "match_id": pl.Utf8,
            "division": pl.Utf8,
            "match_date": pl.Date,
            "home_club_id": pl.Utf8,
            "away_club_id": pl.Utf8,
            "home_goals": pl.Int64,
            "away_goals": pl.Int64,
        },
    )
    model = fit_poisson_dixon_coles(matches, date(2024, 1, 1))
    assert model.n_matches == 0
    assert model.team_strength("anyone") == (1.0, 1.0)
