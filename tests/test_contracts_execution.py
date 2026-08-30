from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from footquant.contracts.execution import (
    LedgerEntry,
    LoggedBet,
    Settlement,
    SettlementResult,
    SettlementSubject,
    SimulatedSignalResult,
)


def test_logged_bet_accepts_decimal_money() -> None:
    bet = LoggedBet(
        bet_id=uuid4(),
        user_id="U1",
        fixture_id="F1",
        bookmaker="bet365",
        market="1x2",
        selection="home",
        price_taken=Decimal("2.50"),
        stake=Decimal("10.00"),
        placed_at=datetime.now(UTC),
    )
    assert bet.stake == Decimal("10.00")


def test_logged_bet_rejects_float_price() -> None:
    with pytest.raises(ValidationError):
        LoggedBet(
            bet_id=uuid4(),
            user_id="U1",
            fixture_id="F1",
            bookmaker="bet365",
            market="1x2",
            selection="home",
            price_taken=2.50,  # float, not Decimal
            stake=Decimal("10.00"),
            placed_at=datetime.now(UTC),
        )


def test_logged_bet_rejects_float_stake() -> None:
    with pytest.raises(ValidationError):
        LoggedBet(
            bet_id=uuid4(),
            user_id="U1",
            fixture_id="F1",
            bookmaker="bet365",
            market="1x2",
            selection="home",
            price_taken=Decimal("2.50"),
            stake=10.0,  # float, not Decimal
            placed_at=datetime.now(UTC),
        )


def test_logged_bet_can_omit_the_originating_signal() -> None:
    bet = LoggedBet(
        bet_id=uuid4(),
        user_id="U1",
        fixture_id="F1",
        bookmaker="bet365",
        market="1x2",
        selection="home",
        price_taken=Decimal("2.50"),
        stake=Decimal("10.00"),
        placed_at=datetime.now(UTC),
    )
    assert bet.signal_fixture_id is None


def test_simulated_signal_result_rejects_float_stake() -> None:
    with pytest.raises(ValidationError):
        SimulatedSignalResult(
            result_id=uuid4(),
            fixture_id="F1",
            market_id="1x2",
            selection_id="home",
            bookmaker="bet365",
            price_at_signal=Decimal("2.50"),
            notional_stake=10.0,  # float, not Decimal
            signalled_at=datetime.now(UTC),
        )


def test_ledger_entry_rejects_float_delta() -> None:
    with pytest.raises(ValidationError):
        LedgerEntry(
            entry_id=uuid4(),
            user_id="U1",
            delta=5.0,
            balance_after=Decimal("105.00"),
            reason="settlement",
            recorded_at=datetime.now(UTC),
        )


def test_settlement_profit_must_match_a_win() -> None:
    with pytest.raises(ValidationError, match="profit"):
        Settlement(
            settlement_id=uuid4(),
            subject_type=SettlementSubject.LOGGED_BET,
            subject_id=uuid4(),
            result=SettlementResult.WON,
            stake=Decimal("10.00"),
            price=Decimal("2.50"),
            profit=Decimal("999.00"),  # should be 10.00 * (2.50 - 1) = 15.00
            settled_at=datetime.now(UTC),
        )


def test_settlement_with_correct_win_profit_is_valid() -> None:
    settlement = Settlement(
        settlement_id=uuid4(),
        subject_type=SettlementSubject.LOGGED_BET,
        subject_id=uuid4(),
        result=SettlementResult.WON,
        stake=Decimal("10.00"),
        price=Decimal("2.50"),
        profit=Decimal("15.00"),
        settled_at=datetime.now(UTC),
    )
    assert settlement.profit == settlement.stake * (settlement.price - 1)


def test_settlement_loss_profit_is_negative_stake() -> None:
    settlement = Settlement(
        settlement_id=uuid4(),
        subject_type=SettlementSubject.SIMULATED_SIGNAL,
        subject_id=uuid4(),
        result=SettlementResult.LOST,
        stake=Decimal("10.00"),
        price=Decimal("2.50"),
        profit=Decimal("-10.00"),
        settled_at=datetime.now(UTC),
    )
    assert settlement.profit == -settlement.stake


def test_settlement_void_profit_must_be_zero() -> None:
    with pytest.raises(ValidationError, match="profit"):
        Settlement(
            settlement_id=uuid4(),
            subject_type=SettlementSubject.LOGGED_BET,
            subject_id=uuid4(),
            result=SettlementResult.VOID,
            stake=Decimal("10.00"),
            price=Decimal("2.50"),
            profit=Decimal("-10.00"),
            settled_at=datetime.now(UTC),
        )
