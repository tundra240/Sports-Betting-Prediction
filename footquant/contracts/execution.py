"""Execution contracts: Order, Fill, LedgerEntry, Settlement. Monetary
fields are `Decimal` with `strict=True`, so a `float` passed for a stake or
a price is rejected at validation time rather than silently accepted —
float money is impossible by construction, not just discouraged by
convention.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(strict=True)]


class OrderSide(StrEnum):
    BACK = "back"
    LAY = "lay"


class OrderStatus(StrEnum):
    PENDING = "pending"
    PARTIALLY_MATCHED = "partially_matched"
    MATCHED = "matched"
    LAPSED = "lapsed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class SettlementResult(StrEnum):
    WON = "won"
    LOST = "lost"
    VOID = "void"


class Order(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    order_id: UUID
    market_id: str
    selection_id: str
    side: OrderSide
    requested_price: Annotated[Decimal, Field(gt=1, strict=True)]
    requested_stake: Annotated[Decimal, Field(gt=0, strict=True)]
    status: OrderStatus
    placed_at: datetime


class Fill(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fill_id: UUID
    order_id: UUID
    matched_price: Annotated[Decimal, Field(gt=1, strict=True)]
    matched_stake: Annotated[Decimal, Field(gt=0, strict=True)]
    filled_at: datetime


class LedgerEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    entry_id: UUID
    order_id: UUID | None = None
    delta: Money
    balance_after: Money
    reason: str
    recorded_at: datetime


class Settlement(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    settlement_id: UUID
    order_id: UUID
    result: SettlementResult
    gross: Money
    commission: Annotated[Decimal, Field(ge=0, strict=True)]
    net: Money
    settled_at: datetime

    @model_validator(mode="after")
    def net_equals_gross_minus_commission(self) -> Settlement:
        expected_net = self.gross - self.commission
        if self.net != expected_net:
            raise ValueError(f"net ({self.net}) must equal gross - commission ({expected_net})")
        return self
