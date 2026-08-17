"""Loads and filters the longest available OHLCV series for an asset."""

from __future__ import annotations

from app.models.schemas import Bar
from app.services.market_data_service import MarketDataService
from app.ticker import normalize_ticker


class HistoricalDataService:
    def __init__(self, market_data: MarketDataService):
        self.market_data = market_data

    def load(self, ticker: str, start_date: str | None = None, end_date: str | None = None) -> tuple[list[Bar], str]:
        symbol = normalize_ticker(ticker).symbol
        bars, provider = self.market_data.get_historical_data(symbol, start_date, end_date)
        bars = [b for b in bars if b.close and b.close > 0]
        bars.sort(key=lambda b: b.date)
        return bars, provider
