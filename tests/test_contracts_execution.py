from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from footquant.contracts.execution import (
    LedgerEntry,
    Order,
    OrderSide,
    OrderStatus,
    Settlement,
    SettlementResult,
)


def test_order_accepts_decimal_money() -> None:
    order = Order(
        order_id=uuid4(),
        market_id="1.234",
        selection_id="56789",
        side=OrderSide.BACK,
        requested_price=Decimal("2.50"),
        requested_stake=Decimal("10.00"),
        status=OrderStatus.PENDING,
        placed_at=datetime.now(UTC),
    )
    assert order.requested_stake == Decimal("10.00")


def test_order_rejects_float_price() -> None:
    with pytest.raises(ValidationError):
        Order(
            order_id=uuid4(),
            market_id="1.234",
            selection_id="56789",
            side=OrderSide.BACK,
            requested_price=2.50,  # float, not Decimal
            requested_stake=Decimal("10.00"),
            status=OrderStatus.PENDING,
            placed_at=datetime.now(UTC),
        )


def test_order_rejects_float_stake() -> None:
    with pytest.raises(ValidationError):
        Order(
            order_id=uuid4(),
            market_id="1.234",
            selection_id="56789",
            side=OrderSide.BACK,
            requested_price=Decimal("2.50"),
            requested_stake=10.0,  # float, not Decimal
            status=OrderStatus.PENDING,
            placed_at=datetime.now(UTC),
        )


def test_ledger_entry_rejects_float_delta() -> None:
    with pytest.raises(ValidationError):
        LedgerEntry(
            entry_id=uuid4(),
            delta=5.0,
            balance_after=Decimal("105.00"),
            reason="settlement",
            recorded_at=datetime.now(UTC),
        )


def test_settlement_net_must_equal_gross_minus_commission() -> None:
    with pytest.raises(ValidationError, match="net"):
        Settlement(
            settlement_id=uuid4(),
            order_id=uuid4(),
            result=SettlementResult.WON,
            gross=Decimal("20.00"),
            commission=Decimal("0.40"),
            net=Decimal("999.00"),  # should be 19.60
            settled_at=datetime.now(UTC),
        )


def test_settlement_with_correct_net_is_valid() -> None:
    settlement = Settlement(
        settlement_id=uuid4(),
        order_id=uuid4(),
        result=SettlementResult.WON,
        gross=Decimal("20.00"),
        commission=Decimal("0.40"),
        net=Decimal("19.60"),
        settled_at=datetime.now(UTC),
    )
    assert settlement.net == settlement.gross - settlement.commission
