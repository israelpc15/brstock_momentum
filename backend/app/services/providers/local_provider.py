"""Local CSV/DB provider for tests, backtests and offline fallback."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from app.config import Settings
from app.domain import b3_close_datetime, utcnow
from app.models.schemas import Bar, Quote
from app.persistence.database import HistoricalBar, get_session_factory
from app.services.providers.base import MarketDataProvider
from app.ticker import normalize_ticker


class LocalProvider(MarketDataProvider):
    name = "local"

    def __init__(self, settings: Settings, extra_dirs: list[Path] | None = None):
        self.settings = settings
        self.extra_dirs = extra_dirs or []

    def _csv_dirs(self) -> list[Path]:
        root = Path(__file__).resolve().parents[4]
        configured = Path(self.settings.historical_dir)
        if not configured.is_absolute():
            configured = root / configured
        dirs = [configured, *self.extra_dirs]
        return dirs

    def _csv_path(self, symbol: str) -> Path | None:
        for directory in self._csv_dirs():
            candidate = directory / f"{symbol}.csv"
            if candidate.exists():
                return candidate
        return None

    def _bars_from_csv(self, symbol: str) -> list[Bar]:
        path = self._csv_path(symbol)
        if path is None:
            return []
        bars: list[Bar] = []
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                close = _to_float(row.get("close") or row.get("Close") or row.get("Adj Close"))
                if close is None:
                    continue
                date_raw = row.get("date") or row.get("Date") or ""
                session = str(date_raw)[:10]
                bars.append(
                    Bar(
                        date=session,
                        open=_to_float(row.get("open") or row.get("Open")) or close,
                        high=_to_float(row.get("high") or row.get("High")) or close,
                        low=_to_float(row.get("low") or row.get("Low")) or close,
                        close=close,
                        volume=_to_float(row.get("volume") or row.get("Volume")),
                    )
                )
        bars.sort(key=lambda b: b.date)
        return bars

    def _bars_from_db(self, symbol: str) -> list[Bar]:
        factory = get_session_factory()
        session = factory()
        try:
            rows = (
                session.query(HistoricalBar)
                .filter(HistoricalBar.ticker == symbol)
                .order_by(HistoricalBar.session_date.asc())
                .all()
            )
            return [
                Bar(
                    date=row.session_date,
                    open=row.open,
                    high=row.high,
                    low=row.low,
                    close=row.close,
                    volume=row.volume,
                )
                for row in rows
            ]
        finally:
            session.close()

    def _all_bars(self, symbol: str) -> list[Bar]:
        bars = self._bars_from_csv(symbol)
        if not bars:
            bars = self._bars_from_db(symbol)
        return bars

    def get_quote(self, ticker: str) -> Quote | None:
        normalized = normalize_ticker(ticker)
        bars = self._all_bars(normalized.symbol)
        if not bars:
            return None
        last = bars[-1]
        session = datetime.fromisoformat(last.date).date()
        return Quote(
            ticker=normalized.symbol,
            provider_ticker=normalized.provider_symbol,
            price=last.close,
            currency="BRL" if normalized.is_b3 else "USD",
            market_timestamp=b3_close_datetime(session),
            retrieved_at=utcnow(),
            provider=self.name,
            source_kind="historical",
            open=last.open,
            high=last.high,
            low=last.low,
            close=last.close,
            volume=last.volume,
        )

    def get_historical_data(
        self,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[Bar] | None:
        normalized = normalize_ticker(ticker)
        bars = self._all_bars(normalized.symbol)
        if start_date:
            bars = [b for b in bars if b.date >= start_date]
        if end_date:
            bars = [b for b in bars if b.date <= end_date]
        return bars or None


def save_bars_csv(directory: Path, ticker: str, bars: list[Bar]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{ticker}.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "open", "high", "low", "close", "volume"])
        writer.writeheader()
        for bar in bars:
            writer.writerow(
                {
                    "date": bar.date,
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "volume": bar.volume,
                }
            )


def _to_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
