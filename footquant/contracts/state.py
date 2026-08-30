"""State-matrix contracts: TeamStateMatrix, PlayerVector. These are the
fixed-shape numeric tensors the GPU simulation engine consumes; shape and
simplex constraints are enforced here so a malformed feature never reaches
the simulator — the roadmap calls this validator "the thing that catches
90% of feature bugs before they reach the GPU" (Module 2).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

SIMPLEX_TOLERANCE = 1e-6


class TeamStateMatrix(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    team_id: str
    as_of_date: date
    zone_count: Annotated[int, Field(ge=1)]

    # zone_count x zone_count: transition_matrix[i] is the probability
    # distribution over the next zone given current zone i. Every row must
    # be a simplex (non-negative, sums to 1).
    transition_matrix: list[list[float]]
    # P(shot this tick | zone) for each zone.
    shot_vector: list[float]
    # P(goal | shot, zone) for each zone, anchored on xG.
    conversion_vector: list[float]
    # P(possession lost | zone), driven by the opponent's defensive
    # pressure in that zone.
    turnover_vector: list[float]

    fatigue_decay_rate: Annotated[float, Field(ge=0.0, le=1.0)] = 0.0
    home_advantage: Annotated[float, Field(gt=0.0)] = 1.0
    rest_days: Annotated[int, Field(ge=0)] = 7
    lineup_strength_delta: float = 0.0
    referee_card_tendency: Annotated[float, Field(ge=0.0)] = 0.0

    @model_validator(mode="after")
    def vectors_match_zone_count(self) -> TeamStateMatrix:
        z = self.zone_count
        if len(self.transition_matrix) != z or any(len(row) != z for row in self.transition_matrix):
            raise ValueError(f"transition_matrix must be {z}x{z}")
        for name, vec in (
            ("shot_vector", self.shot_vector),
            ("conversion_vector", self.conversion_vector),
            ("turnover_vector", self.turnover_vector),
        ):
            if len(vec) != z:
                raise ValueError(f"{name} must have length {z}, got {len(vec)}")
            if any(not (0.0 <= value <= 1.0) for value in vec):
                raise ValueError(f"{name} values must all be within [0, 1]")
        return self

    @model_validator(mode="after")
    def transition_rows_are_simplexes(self) -> TeamStateMatrix:
        for i, row in enumerate(self.transition_matrix):
            if any(value < 0.0 for value in row):
                raise ValueError(f"transition_matrix row {i} has a negative probability")
            total = sum(row)
            if abs(total - 1.0) > SIMPLEX_TOLERANCE:
                raise ValueError(
                    f"transition_matrix row {i} sums to {total}, not 1 "
                    f"(tolerance {SIMPLEX_TOLERANCE})"
                )
        return self


class PlayerVector(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    player_id: str
    team_id: str
    as_of_date: date
    dim: Annotated[int, Field(ge=1)]
    values: list[float]

    @model_validator(mode="after")
    def values_match_dim(self) -> PlayerVector:
        if len(self.values) != self.dim:
            raise ValueError(f"values must have length {self.dim}, got {len(self.values)}")
        return self
