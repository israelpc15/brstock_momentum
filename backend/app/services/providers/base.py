"""Market data provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.schemas import AssetInfo, Bar, Quote


class MarketDataProvider(ABC):
    name: str

    @abstractmethod
    def get_quote(self, ticker: str) -> Quote | None:
        raise NotImplementedError

    @abstractmethod
    def get_historical_data(
        self,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[Bar] | None:
        raise NotImplementedError

    def get_asset_info(self, ticker: str) -> AssetInfo | None:
        return None
