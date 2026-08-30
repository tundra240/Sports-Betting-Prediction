"""Round-trips every contract type through a real DuckDB table using DDL
generated straight from the model. Because the DDL is derived from the
current model on every call rather than hand-copied into a second
definition, there's no separate schema to fall out of sync with the
model — this test is what would actually notice if it ever did: a bug in
the type mapping, a forgotten field, or a value that doesn't survive the
trip shows up immediately as a failed equality check below.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import duckdb
import pytest
from pydantic import BaseModel

from footquant.contracts.events import (
    EventType,
    Lineup,
    LineupPlayer,
    PlayerMatchStat,
    RawMatchEvent,
    RefereeProfile,
)
from footquant.contracts.execution import (
    LedgerEntry,
    LoggedBet,
    Settlement,
    SettlementResult,
    SettlementSubject,
    SimulatedSignalResult,
)
from footquant.contracts.market import DeviggedMarket, EVSignal, OddsTick, Side
from footquant.contracts.simulation import FairOdds, ProbabilityWithError, SimRequest, SimResult
from footquant.contracts.state import PlayerVector, TeamStateMatrix
from footquant.db.schema import model_to_row, row_to_model, table_ddl

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _instances() -> list[BaseModel]:
    return [
        RawMatchEvent(
            match_id="M1",
            minute=10,
            second=30,
            event_type=EventType.SHOT,
            player_id="P1",
            x=80.5,
            y=45.0,
            xg=0.3,
            outcome="on_target",
        ),
        PlayerMatchStat(
            match_id="M1",
            player_id="P1",
            team_id="T1",
            minutes_played=90,
            goals=1,
            assists=1,
            shots=3,
            xg=0.7,
            passes_attempted=40,
            passes_completed=32,
        ),
        Lineup(
            match_id="M1",
            team_id="T1",
            confirmed_at=NOW,
            players=[
                LineupPlayer(player_id="P1", shirt_number=9, position="FW"),
                LineupPlayer(player_id="P2", shirt_number=4, position="DF", is_starting=False),
            ],
        ),
        RefereeProfile(
            referee_id="R1",
            name="A. Referee",
            matches_officiated=120,
            fouls_per_match=22.5,
            yellow_cards_per_match=3.2,
            red_cards_per_match=0.1,
        ),
        TeamStateMatrix(
            team_id="T1",
            as_of_date=date(2026, 1, 1),
            zone_count=3,
            transition_matrix=[[0.5, 0.3, 0.2], [0.2, 0.5, 0.3], [0.1, 0.2, 0.7]],
            shot_vector=[0.01, 0.05, 0.2],
            conversion_vector=[0.0, 0.1, 0.3],
            turnover_vector=[0.1, 0.15, 0.2],
            fatigue_decay_rate=0.1,
            home_advantage=1.1,
            rest_days=5,
            lineup_strength_delta=0.05,
            referee_card_tendency=0.2,
        ),
        PlayerVector(
            player_id="P1", team_id="T1", as_of_date=date(2026, 1, 1), dim=3, values=[0.1, 0.2, 0.3]
        ),
        SimRequest(
            fixture_id="F1",
            home_team_id="T1",
            away_team_id="T2",
            as_of_date=date(2026, 1, 1),
            n_simulations=100_000,
            seed=42,
        ),
        SimResult(
            fixture_id="F1",
            run_id="RUN1",
            simulated_at=NOW,
            n_simulations=100_000,
            home_win=ProbabilityWithError(probability=0.45, standard_error=0.001),
            draw=ProbabilityWithError(probability=0.28, standard_error=0.001),
            away_win=ProbabilityWithError(probability=0.27, standard_error=0.001),
            correct_score_grid=[[0.5, 0.25], [0.15, 0.10]],
            over_2_5=ProbabilityWithError(probability=0.55, standard_error=0.002),
            btts=ProbabilityWithError(probability=0.5, standard_error=0.002),
        ),
        FairOdds(
            fixture_id="F1",
            run_id="RUN1",
            market="1x2",
            selection="home",
            fair_price=1.0 / 0.45,
            probability=0.45,
            standard_error=0.001,
            computed_at=NOW,
        ),
        OddsTick(
            source="betfair",
            market_id="1.234",
            selection_id="56789",
            side=Side.BACK,
            price=2.5,
            size_available=100.0,
            observed_at=NOW,
            received_at=NOW,
        ),
        DeviggedMarket(
            source="betfair",
            market_id="1.234",
            method="multiplicative",
            selection_probabilities={"home": 0.45, "draw": 0.28, "away": 0.27},
            computed_at=NOW,
        ),
        EVSignal(
            fixture_id="F1",
            market_id="1.234",
            selection_id="56789",
            model_probability=0.5,
            market_probability=0.45,
            available_price=2.5,
            ev=0.25,
            fired=True,
            odds_observed_at=NOW,
            sim_snapshot_at=NOW,
            evaluated_at=NOW,
        ),
        LoggedBet(
            bet_id=uuid4(),
            user_id="U1",
            fixture_id="F1",
            bookmaker="bet365",
            market="1x2",
            selection="home",
            price_taken=Decimal("2.50"),
            stake=Decimal("10.00"),
            placed_at=NOW,
            signal_fixture_id="F1",
            signal_market_id="1.234",
            signal_selection_id="56789",
        ),
        SimulatedSignalResult(
            result_id=uuid4(),
            fixture_id="F1",
            market_id="1.234",
            selection_id="56789",
            bookmaker="bet365",
            price_at_signal=Decimal("2.48"),
            notional_stake=Decimal("10.00"),
            signalled_at=NOW,
        ),
        LedgerEntry(
            entry_id=uuid4(),
            user_id="U1",
            bet_id=uuid4(),
            delta=Decimal("-10.00"),
            balance_after=Decimal("90.00"),
            reason="stake_deducted",
            recorded_at=NOW,
        ),
        Settlement(
            settlement_id=uuid4(),
            subject_type=SettlementSubject.LOGGED_BET,
            subject_id=uuid4(),
            result=SettlementResult.WON,
            stake=Decimal("10.00"),
            price=Decimal("2.50"),
            profit=Decimal("15.00"),
            settled_at=NOW,
        ),
    ]


def _round_trip(con: duckdb.DuckDBPyConnection, table_name: str, instance: BaseModel) -> BaseModel:
    model = type(instance)
    con.execute(table_ddl(model, table_name))

    row = model_to_row(instance)
    columns = ", ".join(row.keys())
    placeholders = ", ".join("?" for _ in row)
    con.execute(f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})", list(row.values()))

    result = con.execute(f"SELECT {columns} FROM {table_name}").fetchone()
    assert result is not None
    fetched_row: dict[str, Any] = dict(zip(row.keys(), result, strict=True))
    restored = row_to_model(model, fetched_row)
    return restored


@pytest.mark.parametrize("instance", _instances(), ids=lambda inst: type(inst).__name__)
def test_contract_round_trips_through_a_real_duckdb_table(
    tmp_path: Path, instance: BaseModel
) -> None:
    table_name = f"t_{type(instance).__name__.lower()}"
    con = duckdb.connect(str(tmp_path / "schema_test.duckdb"))
    try:
        restored = _round_trip(con, table_name, instance)
        assert restored == instance
    finally:
        con.close()


def test_optional_none_fields_round_trip_as_null(tmp_path: Path) -> None:
    instance = RawMatchEvent(
        match_id="M1", minute=1, second=0, event_type=EventType.KICKOFF, x=50.0, y=50.0
    )
    assert instance.player_id is None
    assert instance.xg is None

    con = duckdb.connect(str(tmp_path / "null_test.duckdb"))
    try:
        restored = _round_trip(con, "events", instance)
        assert restored == instance
    finally:
        con.close()
