from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from footquant.contracts.simulation import FairOdds, ProbabilityWithError, SimResult


def _prob(p: float, se: float = 0.001) -> ProbabilityWithError:
    return ProbabilityWithError(probability=p, standard_error=se)


def _sim_result(**overrides: object) -> SimResult:
    defaults: dict[str, object] = {
        "fixture_id": "F1",
        "run_id": "R1",
        "simulated_at": datetime.now(UTC),
        "n_simulations": 100_000,
        "home_win": _prob(0.45),
        "draw": _prob(0.28),
        "away_win": _prob(0.27),
        "correct_score_grid": [[0.5, 0.25], [0.15, 0.10]],
        "over_2_5": _prob(0.55),
        "btts": _prob(0.5),
    }
    defaults.update(overrides)
    return SimResult.model_validate(defaults)


def test_valid_sim_result_probabilities_sum_to_one() -> None:
    result = _sim_result()
    total = result.home_win.probability + result.draw.probability + result.away_win.probability
    assert total == pytest.approx(1.0, abs=1e-3)


def test_one_x_two_not_summing_to_one_raises() -> None:
    with pytest.raises(ValidationError, match="sum to"):
        _sim_result(home_win=_prob(0.5), draw=_prob(0.3), away_win=_prob(0.3))


def test_correct_score_grid_not_summing_to_one_raises() -> None:
    with pytest.raises(ValidationError, match="correct_score_grid"):
        _sim_result(correct_score_grid=[[0.5, 0.5], [0.5, 0.5]])


def test_fair_odds_price_consistent_with_probability() -> None:
    odds = FairOdds(
        fixture_id="F1",
        run_id="R1",
        market="1x2",
        selection="home",
        fair_price=2.0,
        probability=0.5,
        standard_error=0.001,
        computed_at=datetime.now(UTC),
    )
    assert odds.fair_price == pytest.approx(1.0 / odds.probability)


def test_fair_odds_price_inconsistent_with_probability_raises() -> None:
    with pytest.raises(ValidationError, match="inconsistent"):
        FairOdds(
            fixture_id="F1",
            run_id="R1",
            market="1x2",
            selection="home",
            fair_price=5.0,  # implies p=0.2, but probability says 0.5
            probability=0.5,
            standard_error=0.001,
            computed_at=datetime.now(UTC),
        )
