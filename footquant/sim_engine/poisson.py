"""Dixon-Coles-adjusted Poisson baseline (P1-08/P1-09): the Phase 1
analytical baseline every later model has to beat.

Attack and defence strength are fit per club_id, not per (club, division)
pair, so a team's strength carries across promotion and relegation
directly (P1-11) — a promoted club's rating going into August is
whatever its time-decayed history from last season's division already
built up, not a blank reset. A per-division "goal environment" scalar
absorbs the fact that, say, League Two averages fewer goals per game
than the Premier League, so the same club-level attack/defence numbers
translate into division-appropriate expected goals wherever the club
happens to be playing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import polars as pl
from scipy.optimize import minimize
from scipy.special import gammaln

MAX_GOALS = 10  # score-grid cutoff; P(more goals than this) is negligible
_DC_RHO_BOUND = 0.3  # keeps tau(x, y) comfortably positive during optimisation
_TAU_FLOOR = 1e-10  # guards log(tau) against a transient non-positive tau mid-optimisation


@dataclass(frozen=True)
class FittedPoissonModel:
    club_ids: list[str]
    attack: dict[str, float]  # club_id -> multiplicative attack strength (1.0 = average)
    defence: dict[str, float]  # club_id -> multiplicative defence strength (1.0 = average)
    division_base: dict[str, float]  # division -> baseline goal rate
    home_advantage: float
    rho: float  # Dixon-Coles low-score correlation
    n_matches: int
    as_of_date: date

    def team_strength(self, club_id: str) -> tuple[float, float]:
        """(attack, defence) for a club — shrinks to league-average
        (1.0, 1.0) for a club with no fitted history at all, which is
        exactly the empirical-Bayes shrinkage default a brand-new club
        (as opposed to a promoted one with prior-division history)
        should get.
        """
        return self.attack.get(club_id, 1.0), self.defence.get(club_id, 1.0)


def dixon_coles_tau(
    home_goals: np.ndarray, away_goals: np.ndarray, lam: np.ndarray, mu: np.ndarray, rho: float
) -> np.ndarray:
    """The Dixon-Coles low-score correction: a plain bivariate-Poisson
    model is known to misprice 0-0, 1-0, 0-1 and 1-1 because goals
    aren't quite independent at low scores. `rho` is fit alongside
    attack/defence rather than fixed.
    """
    tau = np.ones_like(lam)
    is_00 = (home_goals == 0) & (away_goals == 0)
    is_01 = (home_goals == 0) & (away_goals == 1)
    is_10 = (home_goals == 1) & (away_goals == 0)
    is_11 = (home_goals == 1) & (away_goals == 1)
    tau = np.where(is_00, 1 - lam * mu * rho, tau)
    tau = np.where(is_01, 1 + lam * rho, tau)
    tau = np.where(is_10, 1 + mu * rho, tau)
    tau = np.where(is_11, 1 - rho, tau)
    return tau


def _time_decay_weights(
    match_dates: list[date], as_of_date: date, half_life_days: float
) -> np.ndarray:
    days_ago = np.array([(as_of_date - d).days for d in match_dates], dtype=np.float64)
    return np.asarray(0.5 ** (days_ago / half_life_days))


def fit_poisson_dixon_coles(
    matches: pl.DataFrame,
    as_of_date: date,
    half_life_days: float = 70.0,
    min_weight: float = 1e-4,
) -> FittedPoissonModel:
    """Fits attack/defence/home-advantage/rho by maximum likelihood on
    `matches`. Expects columns: match_date, division, home_club_id,
    away_club_id, home_goals, away_goals (see sim_engine/data.py). This
    function trusts the caller on leakage — that's the walk-forward
    harness's job (backtest.py), not a plain fitting routine's.
    """
    if matches.height == 0:
        return FittedPoissonModel([], {}, {}, {}, 1.0, 0.0, 0, as_of_date)

    weights = _time_decay_weights(matches["match_date"].to_list(), as_of_date, half_life_days)
    keep = weights >= min_weight
    frame = matches.filter(pl.Series(keep))
    weights = weights[keep]

    if frame.height == 0:
        return FittedPoissonModel([], {}, {}, {}, 1.0, 0.0, 0, as_of_date)

    club_ids = sorted(set(frame["home_club_id"].to_list()) | set(frame["away_club_id"].to_list()))
    club_index = {c: i for i, c in enumerate(club_ids)}
    divisions = sorted(frame["division"].unique().to_list())
    division_index = {d: i for i, d in enumerate(divisions)}

    home_idx = np.array([club_index[c] for c in frame["home_club_id"].to_list()])
    away_idx = np.array([club_index[c] for c in frame["away_club_id"].to_list()])
    div_idx = np.array([division_index[d] for d in frame["division"].to_list()])
    home_goals = frame["home_goals"].to_numpy().astype(np.float64)
    away_goals = frame["away_goals"].to_numpy().astype(np.float64)

    n_clubs = len(club_ids)
    n_divisions = len(divisions)

    def unpack(theta: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, float]:
        i = 0
        a_free = theta[i : i + n_clubs - 1]
        i += n_clubs - 1
        b_free = theta[i : i + n_clubs - 1]
        i += n_clubs - 1
        log_div = theta[i : i + n_divisions]
        i += n_divisions
        log_home_adv = theta[i]
        i += 1
        rho = theta[i]
        # Sum-to-zero constraint on each side, via a dropped/derived last
        # parameter, resolves the attack*defence scale identifiability
        # otherwise left free by a pure Poisson rate model.
        a = np.append(a_free, -a_free.sum())
        b = np.append(b_free, -b_free.sum())
        return a, b, log_div, log_home_adv, rho

    def neg_log_likelihood(theta: np.ndarray) -> float:
        a, b, log_div, log_home_adv, rho = unpack(theta)
        attack = np.exp(a)
        defence = np.exp(b)
        div_base = np.exp(log_div)
        home_adv = np.exp(log_home_adv)

        lam = div_base[div_idx] * attack[home_idx] * defence[away_idx] * home_adv
        mu = div_base[div_idx] * attack[away_idx] * defence[home_idx]

        ll = (
            home_goals * np.log(lam)
            - lam
            - gammaln(home_goals + 1)
            + away_goals * np.log(mu)
            - mu
            - gammaln(away_goals + 1)
        )
        tau = dixon_coles_tau(home_goals, away_goals, lam, mu, rho)
        ll = ll + np.log(np.clip(tau, _TAU_FLOOR, None))

        return float(-(weights * ll).sum())

    n_params = 2 * (n_clubs - 1) + n_divisions + 2
    theta0 = np.zeros(n_params)
    bounds = [(None, None)] * (n_params - 1) + [(-_DC_RHO_BOUND, _DC_RHO_BOUND)]

    result = minimize(neg_log_likelihood, theta0, method="L-BFGS-B", bounds=bounds)

    a, b, log_div, log_home_adv, rho = unpack(result.x)
    attack = {c: float(np.exp(a[i])) for c, i in club_index.items()}
    defence = {c: float(np.exp(b[i])) for c, i in club_index.items()}
    division_base = {d: float(np.exp(log_div[i])) for d, i in division_index.items()}

    return FittedPoissonModel(
        club_ids=club_ids,
        attack=attack,
        defence=defence,
        division_base=division_base,
        home_advantage=float(np.exp(log_home_adv)),
        rho=float(rho),
        n_matches=frame.height,
        as_of_date=as_of_date,
    )


def _poisson_pmf(k: np.ndarray, lam: float) -> np.ndarray:
    return np.asarray(np.exp(k * np.log(lam) - lam - gammaln(k + 1)))


def predict_score_grid(
    model: FittedPoissonModel,
    home_club_id: str,
    away_club_id: str,
    division: str,
    max_goals: int = MAX_GOALS,
) -> np.ndarray:
    """Returns a (max_goals+1, max_goals+1) grid where grid[i, j] =
    P(home scores i, away scores j), Dixon-Coles adjusted and normalised
    to sum to 1 over the truncated grid.
    """
    attack_home, defence_home = model.team_strength(home_club_id)
    attack_away, defence_away = model.team_strength(away_club_id)
    div_base = model.division_base.get(division, 1.0)

    lam = div_base * attack_home * defence_away * model.home_advantage
    mu = div_base * attack_away * defence_home

    goals = np.arange(max_goals + 1)
    home_pmf = _poisson_pmf(goals, lam)
    away_pmf = _poisson_pmf(goals, mu)
    grid = np.outer(home_pmf, away_pmf)

    for x in (0, 1):
        for y in (0, 1):
            tau = dixon_coles_tau(
                np.array([float(x)]),
                np.array([float(y)]),
                np.array([lam]),
                np.array([mu]),
                model.rho,
            )[0]
            grid[x, y] *= tau

    return np.asarray(grid / grid.sum())
