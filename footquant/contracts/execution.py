"""Execution contracts: LoggedBet, SimulatedSignalResult, LedgerEntry,
Settlement. There is no order book anywhere in this design — the app
never places a bet, so there is nothing here shaped like an `Order` or a
`Fill`. A bookmaker price is either taken or it isn't; a user either logs
what they actually did (`LoggedBet`) or the system records what a signal
would have returned had nobody acted on it at all (`SimulatedSignalResult`).
Both settle the same way, through one shared `Settlement` shape.

Monetary fields are `Decimal` with `strict=True`, so a `float` passed for a
stake or a price is rejected at validation time rather than silently
accepted — float money is impossible by construction, not just
discouraged by convention.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(strict=True)]
Price = Annotated[Decimal, Field(gt=1, strict=True)]
Stake = Annotated[Decimal, Field(gt=0, strict=True)]


class SettlementSubject(StrEnum):
    LOGGED_BET = "logged_bet"
    SIMULATED_SIGNAL = "simulated_signal"


class SettlementResult(StrEnum):
    WON = "won"
    LOST = "lost"
    VOID = "void"


class LoggedBet(BaseModel):
    """A bet the user placed themselves, at their own bookmaker, recorded
    after the fact. The price taken is whatever they actually got — it is
    allowed to differ from the signal that prompted it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    bet_id: UUID
    user_id: str
    fixture_id: str
    bookmaker: str
    market: str
    selection: str
    price_taken: Price
    stake: Stake
    placed_at: datetime
    # The EVSignal this bet followed, if any — optional because a user can
    # log a bet the app never flagged.
    signal_fixture_id: str | None = None
    signal_market_id: str | None = None
    signal_selection_id: str | None = None


class SimulatedSignalResult(BaseModel):
    """What a fired EVSignal would have returned at the best available
    price at the moment it fired. No money moves and no user is involved —
    this runs unconditionally for every signal so the model can be
    validated before anyone risks anything real on it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    result_id: UUID
    fixture_id: str
    market_id: str
    selection_id: str
    bookmaker: str
    price_at_signal: Price
    notional_stake: Stake
    signalled_at: datetime


class LedgerEntry(BaseModel):
    """One balance movement in a user's tracked (not real) bankroll — the
    app never holds or moves actual money, this is bookkeeping only, so
    the numbers in Settings/Performance mean something concrete.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    entry_id: UUID
    user_id: str
    bet_id: UUID | None = None
    delta: Money
    balance_after: Money
    reason: str
    recorded_at: datetime


class Settlement(BaseModel):
    """Settles either a LoggedBet or a SimulatedSignalResult — both are
    just (stake, price, result) once a fixture finishes, so one shape
    covers both rather than duplicating near-identical settlement logic.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    settlement_id: UUID
    subject_type: SettlementSubject
    subject_id: UUID
    result: SettlementResult
    stake: Stake
    price: Price
    profit: Money
    settled_at: datetime

    @model_validator(mode="after")
    def profit_matches_result(self) -> Settlement:
        if self.result == SettlementResult.WON:
            expected_profit = self.stake * (self.price - 1)
        elif self.result == SettlementResult.LOST:
            expected_profit = -self.stake
        else:
            expected_profit = Decimal(0)
        if self.profit != expected_profit:
            raise ValueError(
                f"profit ({self.profit}) does not match result {self.result} "
                f"for stake {self.stake} at price {self.price} "
                f"(expected {expected_profit})"
            )
        return self
