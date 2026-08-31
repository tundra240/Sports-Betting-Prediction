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


def _unpack(
    theta: np.ndarray, n_clubs: int, n_divisions: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, float]:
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


def _neg_log_likelihood_and_grad(
    theta: np.ndarray,
    home_idx: np.ndarray,
    away_idx: np.ndarray,
    div_idx: np.ndarray,
    home_goals: np.ndarray,
    away_goals: np.ndarray,
    weights: np.ndarray,
    n_clubs: int,
    n_divisions: int,
) -> tuple[float, np.ndarray]:
    """Negative log-likelihood plus its analytical gradient. Without
    this, scipy falls back to numerical (finite-difference) gradients,
    which need roughly 2 * n_params extra function evaluations per
    optimiser step — for the ~330 parameters a full-archive fit uses,
    that turned a multi-second fit into a 30+ second one, which is fatal
    once a backtest needs thousands of refits (see backtest.py).
    """
    a, b, log_div, log_home_adv, rho = _unpack(theta, n_clubs, n_divisions)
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
    tau_clipped = np.clip(tau, _TAU_FLOOR, None)
    ll = ll + np.log(tau_clipped)
    nll = -float((weights * ll).sum())

    # d(log-likelihood)/d(lam) and d(.)/d(mu): Poisson part plus the
    # Dixon-Coles correction, which is only non-zero on the four
    # low-score cells.
    dll_dlam = home_goals / lam - 1.0
    dll_dmu = away_goals / mu - 1.0

    is_00 = (home_goals == 0) & (away_goals == 0)
    is_01 = (home_goals == 0) & (away_goals == 1)
    is_10 = (home_goals == 1) & (away_goals == 0)
    is_11 = (home_goals == 1) & (away_goals == 1)

    dtau_dlam = np.where(is_00, -mu * rho, np.where(is_01, rho, 0.0))
    dtau_dmu = np.where(is_00, -lam * rho, np.where(is_10, rho, 0.0))
    dtau_drho = np.where(
        is_00, -lam * mu, np.where(is_01, lam, np.where(is_10, mu, np.where(is_11, -1.0, 0.0)))
    )

    # The floor in tau_clipped is a numerical safety net for bad
    # mid-optimisation iterates; its gradient contribution is zeroed
    # rather than blown up when it's actually active.
    safe = tau > _TAU_FLOOR
    inv_tau = np.where(safe, 1.0 / tau_clipped, 0.0)

    dll_dlam = dll_dlam + inv_tau * dtau_dlam
    dll_dmu = dll_dmu + inv_tau * dtau_dmu
    dll_drho = inv_tau * dtau_drho

    contrib_lam = weights * dll_dlam * lam  # d(ll)/d(log X) for any X multiplying into lam
    contrib_mu = weights * dll_dmu * mu  # ditto for mu

    grad_a = np.zeros(n_clubs)
    grad_b = np.zeros(n_clubs)
    grad_log_div = np.zeros(n_divisions)

    np.add.at(grad_a, home_idx, contrib_lam)  # attack[home] feeds lam
    np.add.at(grad_a, away_idx, contrib_mu)  # attack[away] feeds mu
    np.add.at(grad_b, away_idx, contrib_lam)  # defence[away] feeds lam
    np.add.at(grad_b, home_idx, contrib_mu)  # defence[home] feeds mu
    np.add.at(grad_log_div, div_idx, contrib_lam + contrib_mu)  # division base feeds both

    grad_log_home_adv = contrib_lam.sum()  # home advantage only multiplies into lam
    grad_rho = float((weights * dll_drho).sum())

    # These are gradients of the log-likelihood (being maximised);
    # negate for the negative log-likelihood scipy minimises.
    grad_a *= -1
    grad_b *= -1
    grad_log_div *= -1
    grad_log_home_adv *= -1
    grad_rho *= -1

    # Same sum-to-zero reparameterisation as _unpack: a[-1] = -sum(a_free),
    # so d(NLL)/d(a_free[i]) = d(NLL)/d(a[i]) - d(NLL)/d(a[-1]).
    grad_a_free = grad_a[:-1] - grad_a[-1]
    grad_b_free = grad_b[:-1] - grad_b[-1]

    grad = np.concatenate([grad_a_free, grad_b_free, grad_log_div, [grad_log_home_adv], [grad_rho]])
    return nll, grad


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

    n_params = 2 * (n_clubs - 1) + n_divisions + 2
    theta0 = np.zeros(n_params)
    bounds = [(None, None)] * (n_params - 1) + [(-_DC_RHO_BOUND, _DC_RHO_BOUND)]

    result = minimize(
        _neg_log_likelihood_and_grad,
        theta0,
        args=(home_idx, away_idx, div_idx, home_goals, away_goals, weights, n_clubs, n_divisions),
        jac=True,
        method="L-BFGS-B",
        bounds=bounds,
    )

    a, b, log_div, log_home_adv, rho = _unpack(result.x, n_clubs, n_divisions)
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
