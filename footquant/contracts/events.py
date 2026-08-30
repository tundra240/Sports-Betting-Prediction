"""Event-level ingestion contracts: RawMatchEvent, PlayerMatchStat, Lineup,
RefereeProfile. Every ingested API response is parsed into these before
storage — raw JSON is archived separately (`raw_*` tables) and is never
treated as the primary format (roadmap Module 1, step 1).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EventType(StrEnum):
    PASS = "pass"
    CARRY = "carry"
    SHOT = "shot"
    GOAL = "goal"
    TACKLE = "tackle"
    INTERCEPTION = "interception"
    FOUL = "foul"
    CARD = "card"
    SUBSTITUTION = "substitution"
    KICKOFF = "kickoff"
    OTHER = "other"


_SHOT_EVENT_TYPES = {EventType.SHOT, EventType.GOAL}


class RawMatchEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    match_id: str
    minute: Annotated[int, Field(ge=0, le=130)]
    second: Annotated[int, Field(ge=0, le=59)]
    event_type: EventType
    player_id: str | None = None
    # Pitch position as a percentage of pitch length/width (0-100), the
    # common normalised convention across providers regardless of pitch
    # dimensions.
    x: Annotated[float, Field(ge=0.0, le=100.0)]
    y: Annotated[float, Field(ge=0.0, le=100.0)]
    xg: Annotated[float, Field(ge=0.0, le=1.0)] | None = None
    outcome: str | None = None

    @model_validator(mode="after")
    def xg_only_on_shot_events(self) -> RawMatchEvent:
        if self.xg is not None and self.event_type not in _SHOT_EVENT_TYPES:
            raise ValueError(f"xg is only valid on shot/goal events, got {self.event_type}")
        return self


class PlayerMatchStat(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    match_id: str
    player_id: str
    team_id: str
    minutes_played: Annotated[int, Field(ge=0, le=130)]
    goals: Annotated[int, Field(ge=0)] = 0
    assists: Annotated[int, Field(ge=0)] = 0
    shots: Annotated[int, Field(ge=0)] = 0
    xg: Annotated[float, Field(ge=0.0)] = 0.0
    passes_attempted: Annotated[int, Field(ge=0)] = 0
    passes_completed: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def completed_passes_within_attempted(self) -> PlayerMatchStat:
        if self.passes_completed > self.passes_attempted:
            raise ValueError(
                f"passes_completed ({self.passes_completed}) cannot exceed "
                f"passes_attempted ({self.passes_attempted})"
            )
        return self

    @model_validator(mode="after")
    def goals_within_shots(self) -> PlayerMatchStat:
        if self.goals > self.shots:
            raise ValueError(f"goals ({self.goals}) cannot exceed shots ({self.shots})")
        return self


class LineupPlayer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    player_id: str
    shirt_number: Annotated[int, Field(ge=1, le=99)]
    position: str
    is_starting: bool = True


class Lineup(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    match_id: str
    team_id: str
    confirmed_at: datetime
    players: Annotated[list[LineupPlayer], Field(min_length=1)]

    @model_validator(mode="after")
    def starting_eleven_and_unique_shirt_numbers(self) -> Lineup:
        starters = [p for p in self.players if p.is_starting]
        if len(starters) > 11:
            raise ValueError(f"too many starting players: {len(starters)} (max 11)")
        shirt_numbers = [p.shirt_number for p in self.players]
        if len(shirt_numbers) != len(set(shirt_numbers)):
            raise ValueError("duplicate shirt numbers in lineup")
        return self


class RefereeProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    referee_id: str
    name: str
    matches_officiated: Annotated[int, Field(ge=0)] = 0
    fouls_per_match: Annotated[float, Field(ge=0.0)] = 0.0
    yellow_cards_per_match: Annotated[float, Field(ge=0.0)] = 0.0
    red_cards_per_match: Annotated[float, Field(ge=0.0)] = 0.0
