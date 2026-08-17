"""Yahoo Finance provider. The only module that may import yfinance."""

from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd

from app.config import Settings
from app.domain import TZ_SP, ensure_aware, utcnow
from app.models.schemas import AssetInfo, Bar, Quote
from app.services.providers.base import MarketDataProvider
from app.ticker import normalize_ticker

logger = logging.getLogger(__name__)


class YahooProvider(MarketDataProvider):
    name = "yahoo"

    def __init__(self, settings: Settings):
        self.settings = settings

    def _history_frame(self, provider_symbol: str, start_date: str | None, end_date: str | None) -> pd.DataFrame | None:
        import yfinance as yf

        ticker = yf.Ticker(provider_symbol)
        kwargs: dict = {"auto_adjust": True, "timeout": self.settings.market_data_request_timeout}
        if start_date or end_date:
            kwargs["start"] = start_date
            kwargs["end"] = end_date
        else:
            kwargs["period"] = "max"
        try:
            frame = ticker.history(**kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Yahoo history failed for %s: %s", provider_symbol, exc)
            return None
        if frame is None or frame.empty:
            return None
        return frame

    def get_quote(self, ticker: str) -> Quote | None:
        import yfinance as yf

        normalized = normalize_ticker(ticker)
        frame = self._history_frame(normalized.provider_symbol, None, None)
        if frame is None or frame.empty:
            return None
        last = frame.iloc[-1]
        close = float(last["Close"])
        price = close
        try:
            fast = yf.Ticker(normalized.provider_symbol).fast_info
            last_price = getattr(fast, "last_price", None)
            if last_price is not None and float(last_price) > 0:
                price = float(last_price)
        except Exception as exc:  # noqa: BLE001
            logger.info("Yahoo fast_info unavailable for %s: %s", normalized.symbol, exc)

        index_value = frame.index[-1]
        if isinstance(index_value, datetime):
            market_ts = ensure_aware(index_value.to_pydatetime() if hasattr(index_value, "to_pydatetime") else index_value)
            if market_ts.tzinfo is None:
                market_ts = market_ts.replace(tzinfo=TZ_SP)
        else:
            market_ts = utcnow()

        return Quote(
            ticker=normalized.symbol,
            provider_ticker=normalized.provider_symbol,
            price=price,
            currency="BRL" if normalized.is_b3 else "USD",
            market_timestamp=market_ts,
            retrieved_at=utcnow(),
            provider=self.name,
            open=_float_or_none(last.get("Open")),
            high=_float_or_none(last.get("High")),
            low=_float_or_none(last.get("Low")),
            close=close,
            volume=_float_or_none(last.get("Volume")),
        )

    def get_historical_data(
        self,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[Bar] | None:
        normalized = normalize_ticker(ticker)
        frame = self._history_frame(normalized.provider_symbol, start_date, end_date)
        if frame is None:
            return None
        bars: list[Bar] = []
        for idx, row in frame.iterrows():
            session = idx.date().isoformat() if hasattr(idx, "date") else str(idx)[:10]
            close = _float_or_none(row.get("Close"))
            if close is None:
                continue
            bars.append(
                Bar(
                    date=session,
                    open=_float_or_none(row.get("Open")),
                    high=_float_or_none(row.get("High")),
                    low=_float_or_none(row.get("Low")),
                    close=close,
                    volume=_float_or_none(row.get("Volume")),
                )
            )
        return bars or None

    def get_asset_info(self, ticker: str) -> AssetInfo | None:
        import yfinance as yf

        normalized = normalize_ticker(ticker)
        try:
            info = yf.Ticker(normalized.provider_symbol).info or {}
        except Exception as exc:  # noqa: BLE001
            logger.info("Yahoo info unavailable for %s: %s", normalized.symbol, exc)
            return None
        if not info:
            return None
        return AssetInfo(
            ticker=normalized.symbol,
            name=info.get("longName") or info.get("shortName"),
            extras={
                "sector": info.get("sector"),
                "trailingPE": info.get("trailingPE"),
                "returnOnEquity": info.get("returnOnEquity"),
                "profitMargins": info.get("profitMargins"),
                "dividendYield": info.get("dividendYield"),
                "enterpriseToEbitda": info.get("enterpriseToEbitda"),
            },
        )


def _float_or_none(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number
