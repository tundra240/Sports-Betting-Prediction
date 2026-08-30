"""Configuration layer: loads config/settings.yaml and config/risk.yaml,
overridable by environment variables / .env. Secret fields (API keys,
credentials) have no YAML source at all — they can only ever come from
the environment, so a secret can never end up committed to the repo.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"

Mode = Literal["paper", "live"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FOOTQUANT_",
        yaml_file=CONFIG_DIR / "settings.yaml",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    mode: Mode = "paper"
    # A second, independent flag required (in addition to mode="live") before
    # live trading is possible — see roadmap P4-08. Defaults off; env-only.
    live_mode_confirm: bool = False

    # Two separate DuckDB files, not one: DuckDB is single-writer per file,
    # and the slow loop (core data) and fast loop (market ticks) write
    # independently — sharing a file would serialize them against each
    # other. See docs/adr/0002-duckdb-file-split.md.
    core_duckdb_path: Path = Path("data/core.duckdb")
    market_duckdb_path: Path = Path("data/market.duckdb")
    log_level: str = "INFO"

    football_data_api_key: SecretStr | None = None
    betfair_app_key: SecretStr | None = None
    betfair_username: SecretStr | None = None
    betfair_password: SecretStr | None = None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )


class RiskSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FOOTQUANT_RISK_",
        yaml_file=CONFIG_DIR / "risk.yaml",
        extra="forbid",
    )

    kelly_fraction: float = Field(default=0.25, gt=0, le=1)
    daily_stop_loss: float = Field(gt=0)
    per_bet_liability_cap: float = Field(gt=0)
    per_market_exposure_cap: float = Field(gt=0)
    min_stake: float = Field(default=2.0, gt=0)
    commission_rate: float = Field(default=0.02, ge=0, lt=1)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )
