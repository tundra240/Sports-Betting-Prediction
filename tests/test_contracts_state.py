from datetime import date

import pytest
from pydantic import ValidationError

from footquant.contracts.state import PlayerVector, TeamStateMatrix


def _team_state(**overrides: object) -> TeamStateMatrix:
    defaults: dict[str, object] = {
        "team_id": "T1",
        "as_of_date": date(2026, 1, 1),
        "division": "E0",
        "shots_for_per_match": 13.5,
        "shots_against_per_match": 10.2,
        "shot_on_target_ratio": 0.35,
        "conversion_rate": 0.28,
    }
    defaults.update(overrides)
    return TeamStateMatrix.model_validate(defaults)


def test_valid_team_state_round_trips() -> None:
    state = _team_state()
    assert state.division == "E0"


def test_shot_on_target_ratio_above_one_raises() -> None:
    with pytest.raises(ValidationError):
        _team_state(shot_on_target_ratio=1.5)


def test_conversion_rate_below_zero_raises() -> None:
    with pytest.raises(ValidationError):
        _team_state(conversion_rate=-0.1)


def test_negative_shots_for_raises() -> None:
    with pytest.raises(ValidationError):
        _team_state(shots_for_per_match=-1.0)


def test_zero_home_advantage_raises() -> None:
    with pytest.raises(ValidationError):
        _team_state(home_advantage=0.0)


def test_negative_rest_days_raises() -> None:
    with pytest.raises(ValidationError):
        _team_state(rest_days=-1)


def test_context_modifiers_default_sensibly() -> None:
    state = _team_state()
    assert state.home_advantage == 1.0
    assert state.rest_days == 7
    assert state.referee_card_tendency == 0.0


def test_player_vector_shape_mismatch_raises() -> None:
    with pytest.raises(ValidationError, match="values must have length"):
        PlayerVector(
            player_id="P1",
            team_id="T1",
            as_of_date=date(2026, 1, 1),
            dim=5,
            values=[0.1, 0.2, 0.3],
        )


def test_player_vector_matching_shape_is_valid() -> None:
    vector = PlayerVector(
        player_id="P1",
        team_id="T1",
        as_of_date=date(2026, 1, 1),
        dim=3,
        values=[0.1, 0.2, 0.3],
    )
    assert len(vector.values) == vector.dim
