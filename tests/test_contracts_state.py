from datetime import date

import pytest
from pydantic import ValidationError

from footquant.contracts.state import PlayerVector, TeamStateMatrix


def _matrix(**overrides: object) -> TeamStateMatrix:
    defaults: dict[str, object] = {
        "team_id": "T1",
        "as_of_date": date(2026, 1, 1),
        "zone_count": 3,
        "transition_matrix": [
            [0.5, 0.3, 0.2],
            [0.2, 0.5, 0.3],
            [0.1, 0.2, 0.7],
        ],
        "shot_vector": [0.01, 0.05, 0.2],
        "conversion_vector": [0.0, 0.1, 0.3],
        "turnover_vector": [0.1, 0.15, 0.2],
    }
    defaults.update(overrides)
    return TeamStateMatrix.model_validate(defaults)


def test_valid_matrix_round_trips() -> None:
    matrix = _matrix()
    assert matrix.zone_count == 3


def test_non_normalised_transition_row_raises() -> None:
    with pytest.raises(ValidationError, match="sums to"):
        _matrix(
            transition_matrix=[
                [0.5, 0.3, 0.3],  # sums to 1.1, not a simplex
                [0.2, 0.5, 0.3],
                [0.1, 0.2, 0.7],
            ]
        )


def test_negative_transition_probability_raises() -> None:
    with pytest.raises(ValidationError):
        _matrix(
            transition_matrix=[
                [1.1, -0.1, 0.0],
                [0.2, 0.5, 0.3],
                [0.1, 0.2, 0.7],
            ]
        )


def test_wrong_shaped_transition_matrix_raises() -> None:
    with pytest.raises(ValidationError, match="3x3"):
        _matrix(transition_matrix=[[1.0, 0.0], [0.0, 1.0]])


def test_wrong_length_shot_vector_raises() -> None:
    with pytest.raises(ValidationError, match="shot_vector"):
        _matrix(shot_vector=[0.1, 0.2])


def test_shot_vector_value_out_of_range_raises() -> None:
    with pytest.raises(ValidationError, match="within \\[0, 1\\]"):
        _matrix(shot_vector=[0.1, 0.2, 1.5])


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
