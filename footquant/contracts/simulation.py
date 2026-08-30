"""Simulation contracts: SimRequest, SimResult, FairOdds. Every probability
the sim engine returns carries a Monte Carlo standard error alongside it,
so consumers can gate on it — the roadmap warns that rare-event markets
(e.g. an exotic correct score) have large relative MC error and shouldn't
be bet off raw simulation counts without that check.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROBABILITY_SUM_TOLERANCE = 1e-3


class SimRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fixture_id: str
    home_team_id: str
    away_team_id: str
    as_of_date: date
    n_simulations: Annotated[int, Field(ge=1)]
    seed: int | None = None


class ProbabilityWithError(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    probability: Annotated[float, Field(ge=0.0, le=1.0)]
    standard_error: Annotated[float, Field(ge=0.0)]


class SimResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fixture_id: str
    run_id: str
    simulated_at: datetime
    n_simulations: Annotated[int, Field(ge=1)]

    home_win: ProbabilityWithError
    draw: ProbabilityWithError
    away_win: ProbabilityWithError

    # correct_score_grid[i][j] = P(home scores i, away scores j).
    correct_score_grid: list[list[float]]
    over_2_5: ProbabilityWithError
    btts: ProbabilityWithError

    @model_validator(mode="after")
    def one_x_two_sums_to_one(self) -> SimResult:
        total = self.home_win.probability + self.draw.probability + self.away_win.probability
        if abs(total - 1.0) > PROBABILITY_SUM_TOLERANCE:
            raise ValueError(
                f"home/draw/away probabilities sum to {total}, not 1 "
                f"(tolerance {PROBABILITY_SUM_TOLERANCE})"
            )
        return self

    @model_validator(mode="after")
    def correct_score_grid_sums_to_one(self) -> SimResult:
        total = sum(sum(row) for row in self.correct_score_grid)
        if abs(total - 1.0) > PROBABILITY_SUM_TOLERANCE:
            raise ValueError(
                f"correct_score_grid sums to {total}, not 1 (tolerance {PROBABILITY_SUM_TOLERANCE})"
            )
        return self


class FairOdds(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fixture_id: str
    run_id: str
    market: str  # e.g. "1x2", "over_2_5", "btts"
    selection: str  # e.g. "home", "draw", "away", "over", "under", "yes", "no"
    fair_price: Annotated[float, Field(gt=1.0)]
    probability: Annotated[float, Field(gt=0.0, le=1.0)]
    standard_error: Annotated[float, Field(ge=0.0)]
    computed_at: datetime

    @model_validator(mode="after")
    def fair_price_matches_probability(self) -> FairOdds:
        implied_price = 1.0 / self.probability
        if abs(implied_price - self.fair_price) > 1e-2 * implied_price:
            raise ValueError(
                f"fair_price {self.fair_price} is inconsistent with probability "
                f"{self.probability} (expected ~{implied_price:.4f})"
            )
        return self
