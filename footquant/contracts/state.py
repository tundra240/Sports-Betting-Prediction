"""State contracts: TeamStateMatrix, PlayerVector.

TeamStateMatrix carries the shot-generation profile the Phase 2 Monte
Carlo model consumes (roadmap Module 2/3): free CSV data has no event
coordinates, so there is no pitch-zone transition matrix to estimate —
the state is a small set of per-team rates and ratios instead, each
independently ablatable (P2-03/P2-04). This replaces an earlier
zone-transition design built for a GPU Markov engine that assumed
event-level data this project doesn't have in its offline phase.

PlayerVector is unused for now — lineups aren't ingested in the offline
phase either — but is left as-is for when live data (and therefore
per-player features) returns.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TeamStateMatrix(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    team_id: str
    as_of_date: date
    division: str  # e.g. "E0" — bookmaker attention, and any edge, varies by division

    # P2-01: shot generation, time-decayed and shrunk toward the division mean.
    shots_for_per_match: Annotated[float, Field(ge=0.0)]
    shots_against_per_match: Annotated[float, Field(ge=0.0)]

    # P2-02: shot quality proxy in place of xG, which free data doesn't carry.
    # Of this team's own shots: the fraction on target, and of those, the
    # fraction converted to goals.
    shot_on_target_ratio: Annotated[float, Field(ge=0.0, le=1.0)]
    conversion_rate: Annotated[float, Field(ge=0.0, le=1.0)]

    # P2-03: contextual modifiers.
    home_advantage: Annotated[float, Field(gt=0.0)] = 1.0
    rest_days: Annotated[int, Field(ge=0)] = 7
    referee_card_tendency: Annotated[float, Field(ge=0.0)] = 0.0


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
