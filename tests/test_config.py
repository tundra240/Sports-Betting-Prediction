import pytest

from footquant.config import RiskSettings, Settings


def test_settings_defaults_to_paper_mode() -> None:
    settings = Settings(_env_file=None)
    assert settings.mode == "paper"


def test_settings_accepts_live_mode_via_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOOTQUANT_MODE", "live")
    monkeypatch.setenv("FOOTQUANT_LIVE_MODE_CONFIRM", "true")
    settings = Settings(_env_file=None)
    assert settings.mode == "live"
    assert settings.live_mode_confirm is True


def test_risk_settings_loads_from_yaml() -> None:
    risk = RiskSettings()
    assert 0 < risk.kelly_fraction <= 1
    assert risk.daily_stop_loss > 0
    assert risk.per_bet_liability_cap > 0


def test_no_secrets_present_without_env_vars() -> None:
    settings = Settings(_env_file=None)
    assert settings.football_data_api_key is None
    assert settings.betfair_app_key is None
    assert settings.betfair_username is None
    assert settings.betfair_password is None
