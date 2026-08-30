from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from footquant.contracts.events import (
    EventType,
    Lineup,
    LineupPlayer,
    PlayerMatchStat,
    RawMatchEvent,
    RefereeProfile,
)


def _event(**overrides: object) -> RawMatchEvent:
    defaults: dict[str, object] = {
        "match_id": "M1",
        "minute": 10,
        "second": 30,
        "event_type": EventType.PASS,
        "player_id": "P1",
        "x": 50.0,
        "y": 50.0,
    }
    defaults.update(overrides)
    return RawMatchEvent.model_validate(defaults)


def test_valid_event_round_trips() -> None:
    event = _event()
    assert event.event_type == EventType.PASS


def test_event_rejects_minute_out_of_range() -> None:
    with pytest.raises(ValidationError):
        _event(minute=200)


def test_event_rejects_pitch_coordinate_out_of_range() -> None:
    with pytest.raises(ValidationError):
        _event(x=150.0)


def test_event_rejects_unknown_event_type() -> None:
    with pytest.raises(ValidationError):
        _event(event_type="not-a-real-event-type")


def test_xg_rejected_on_non_shot_event() -> None:
    with pytest.raises(ValidationError):
        _event(event_type=EventType.PASS, xg=0.1)


def test_xg_accepted_on_shot_event() -> None:
    event = _event(event_type=EventType.SHOT, xg=0.3)
    assert event.xg == 0.3


def test_player_match_stat_rejects_completed_exceeding_attempted() -> None:
    with pytest.raises(ValidationError):
        PlayerMatchStat(
            match_id="M1",
            player_id="P1",
            team_id="T1",
            minutes_played=90,
            passes_attempted=10,
            passes_completed=20,
        )


def test_player_match_stat_rejects_goals_exceeding_shots() -> None:
    with pytest.raises(ValidationError):
        PlayerMatchStat(
            match_id="M1",
            player_id="P1",
            team_id="T1",
            minutes_played=90,
            shots=1,
            goals=2,
        )


def test_lineup_rejects_more_than_eleven_starters() -> None:
    players = [
        LineupPlayer(player_id=f"P{i}", shirt_number=i, position="MF", is_starting=True)
        for i in range(1, 13)
    ]
    with pytest.raises(ValidationError):
        Lineup(match_id="M1", team_id="T1", confirmed_at=datetime.now(UTC), players=players)


def test_lineup_rejects_duplicate_shirt_numbers() -> None:
    players = [
        LineupPlayer(player_id="P1", shirt_number=9, position="FW"),
        LineupPlayer(player_id="P2", shirt_number=9, position="MF"),
    ]
    with pytest.raises(ValidationError):
        Lineup(match_id="M1", team_id="T1", confirmed_at=datetime.now(UTC), players=players)


def test_lineup_rejects_empty_player_list() -> None:
    with pytest.raises(ValidationError):
        Lineup(match_id="M1", team_id="T1", confirmed_at=datetime.now(UTC), players=[])


def test_referee_profile_rejects_negative_rate() -> None:
    with pytest.raises(ValidationError):
        RefereeProfile(referee_id="R1", name="A. Referee", fouls_per_match=-1.0)


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _event(unexpected_field="surprise")
