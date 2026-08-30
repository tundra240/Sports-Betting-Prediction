"""Market contracts: OddsTick, DeviggedMarket, EVSignal. Every model
carries explicit source and timestamp fields so the EV filter can reject
stale odds or simulation snapshots — the roadmap's Module 4 requires
discarding quotes/snapshots older than a configurable threshold (e.g. >2s
for odds ticks).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROBABILITY_SUM_TOLERANCE = 1e-3


class Side(StrEnum):
    BACK = "back"
    LAY = "lay"


class OddsTick(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str  # exchange/provider name, e.g. "betfair"
    market_id: str
    selection_id: str
    side: Side
    price: Annotated[float, Field(gt=1.0)]
    size_available: Annotated[float, Field(ge=0.0)]
    observed_at: datetime
    received_at: datetime

    @model_validator(mode="after")
    def received_not_before_observed(self) -> OddsTick:
        if self.received_at < self.observed_at:
            raise ValueError("received_at cannot be before observed_at")
        return self


class DeviggedMarket(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    market_id: str
    method: str  # "multiplicative" | "shin" | "mid_price"
    selection_probabilities: dict[str, float]
    computed_at: datetime

    @model_validator(mode="after")
    def probabilities_are_valid_and_sum_to_one(self) -> DeviggedMarket:
        if any(p < 0.0 for p in self.selection_probabilities.values()):
            raise ValueError("selection_probabilities cannot be negative")
        total = sum(self.selection_probabilities.values())
        if abs(total - 1.0) > PROBABILITY_SUM_TOLERANCE:
            raise ValueError(
                f"selection_probabilities sum to {total}, not 1 "
                f"(tolerance {PROBABILITY_SUM_TOLERANCE})"
            )
        return self


class EVSignal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fixture_id: str
    market_id: str
    selection_id: str
    model_probability: Annotated[float, Field(ge=0.0, le=1.0)]
    market_probability: Annotated[float, Field(ge=0.0, le=1.0)]
    available_price: Annotated[float, Field(gt=1.0)]
    ev: float
    fired: bool
    odds_observed_at: datetime
    sim_snapshot_at: datetime
    evaluated_at: datetime

    @model_validator(mode="after")
    def ev_matches_formula(self) -> EVSignal:
        expected_ev = self.model_probability * self.available_price - 1.0
        if abs(expected_ev - self.ev) > 1e-6:
            raise ValueError(
                f"ev {self.ev} does not match model_probability*price-1 ({expected_ev})"
            )
        return self
