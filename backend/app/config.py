"""Centralized configuration. Numeric parameters must not be scattered in services."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    market_data_primary_provider: str = "yahoo"
    market_data_fallback_providers: str = "statusinvest,local"
    market_data_cache_ttl_seconds: int = 900
    market_data_max_age_days: int = 1
    market_data_request_timeout: float = 10.0
    market_data_max_retries: int = 3
    market_data_max_price_divergence_percent: float = 1.0
    market_data_cross_validate: bool = True

    statusinvest_base_url: str = "https://statusinvest.com.br/acoes"
    statusinvest_price_url: str = "https://statusinvest.com.br/acao/tickerprice"
    statusinvest_min_interval_seconds: float = 2.0
    statusinvest_circuit_failures: int = 5
    statusinvest_circuit_cooldown_seconds: int = 300
    statusinvest_user_agent: str = (
        "stocks-momentum/1.0 (quantitative research; local development)"
    )

    database_url: str = "sqlite:///./data/momentum.db"
    historical_dir: str = "./data/historical"

    ma_periods: tuple[int, int, int, int] = (20, 50, 120, 200)
    ma_slope_lookback: int = 5
    return_periods: tuple[int, ...] = (1, 5, 20, 30, 60, 120, 252)
    high_low_periods: tuple[int, ...] = (20, 60, 120, 252)
    streak_lookback: int = 20
    volatility_period: int = 20
    acceleration_short_period: int = 20
    acceleration_medium_period: int = 60
    acceleration_long_period: int = 120

    weight_short: float = 20.0
    weight_medium: float = 20.0
    weight_long: float = 15.0
    weight_extension: float = 15.0
    weight_high: float = 10.0
    weight_avg_price: float = 20.0

    sell_band_none: int = 39
    sell_band_watch: int = 59
    sell_band_moderate: int = 74
    sell_band_strong: int = 89

    buy_band_none: int = 39
    buy_band_watch: int = 59
    buy_band_moderate: int = 74
    buy_band_strong: int = 89

    core_percent: float = 0.80
    tactical_percent: float = 0.20
    cycle_new_high_percent: float = 0.02

    sell_ladder: list[dict[str, float]] = Field(
        default_factory=lambda: [
            {"gain": 0.50, "fraction": 0.05},
            {"gain": 0.70, "fraction": 0.05},
            {"gain": 0.90, "fraction": 0.05},
            {"gain": 1.20, "fraction": 0.05},
        ]
    )
    rebuy_ladder: list[dict[str, float]] = Field(
        default_factory=lambda: [
            {"drawdown": -0.10, "fraction": 0.00},
            {"drawdown": -0.15, "fraction": 0.25},
            {"drawdown": -0.20, "fraction": 0.25},
            {"drawdown": -0.25, "fraction": 0.25},
            {"drawdown": -0.30, "fraction": 0.25},
        ]
    )

    backtest_initial_cash: float = 10000.0
    backtest_cost_bps: float = 10.0
    backtest_tax_rate: float = 0.15

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    @field_validator("sell_ladder", "rebuy_ladder", mode="before")
    @classmethod
    def _parse_ladder(cls, value: Any) -> Any:
        if isinstance(value, str):
            import json

            return json.loads(value)
        return value

    @property
    def fallback_providers(self) -> list[str]:
        return [p.strip() for p in self.market_data_fallback_providers.split(",") if p.strip()]

    @property
    def provider_chain(self) -> list[str]:
        chain = [self.market_data_primary_provider]
        for name in self.fallback_providers:
            if name not in chain:
                chain.append(name)
        return chain

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def score_weights(self) -> dict[str, float]:
        return {
            "short": self.weight_short,
            "medium": self.weight_medium,
            "long": self.weight_long,
            "extension": self.weight_extension,
            "high": self.weight_high,
            "avg_price": self.weight_avg_price,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
