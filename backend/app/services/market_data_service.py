"""Orchestrates market data providers: cache, freshness, fallback, cross-validation."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings
from app.domain import format_datetime_br, is_stale, now_sp, utcnow
from app.models.schemas import AssetInfo, Bar, Quote
from app.persistence.database import HistoricalBar, ProviderLog, QuoteCache
from app.services.providers.base import MarketDataProvider
from app.services.providers.local_provider import LocalProvider, save_bars_csv
from app.services.providers.statusinvest_provider import StatusInvestProvider
from app.services.providers.yahoo_provider import YahooProvider
from app.ticker import normalize_ticker

logger = logging.getLogger(__name__)


class MarketDataService:
    def __init__(self, settings: Settings, session_factory, providers: dict[str, MarketDataProvider] | None = None):
        self.settings = settings
        self.session_factory = session_factory
        self.providers = providers or {
            "yahoo": YahooProvider(settings),
            "statusinvest": StatusInvestProvider(settings),
            "local": LocalProvider(settings),
        }

    def _session(self) -> Session:
        return self.session_factory()

    def get_quote(self, ticker: str, *, allow_cache: bool = True) -> Quote | None:
        normalized = normalize_ticker(ticker)
        if allow_cache:
            cached = self._cached_quote(normalized.symbol)
            if cached is not None:
                cached.source_kind = "cache"
                cached.warnings = list(cached.warnings) + ["cache"]
                return cached

        last_valid: Quote | None = None
        quotes_by_provider: dict[str, Quote] = {}
        for name in self.settings.provider_chain:
            provider = self.providers.get(name)
            if provider is None:
                continue
            started = utcnow()
            quote = None
            error = None
            try:
                quote = provider.get_quote(normalized.symbol)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
                logger.warning("Provider %s failed for %s: %s", name, normalized.symbol, exc)
            ended = utcnow()
            if quote is not None and self._quote_usable(quote):
                quote.is_stale = is_stale(quote.market_timestamp, now_sp().date(), self.settings.market_data_max_age_days)
                if quote.is_stale:
                    logger.warning(
                        "Stale quote ticker=%s provider=%s market_timestamp=%s",
                        quote.ticker,
                        quote.provider,
                        quote.market_timestamp.isoformat(),
                    )
                    quote.warnings.append("stale")
                quotes_by_provider[name] = quote
                self._log_provider(normalized.symbol, name, started, ended, True, quote.market_timestamp, quote.is_stale, None)
                if not quote.is_stale or last_valid is None:
                    last_valid = quote
                    if not quote.is_stale:
                        break
            else:
                self._log_provider(normalized.symbol, name, started, ended, False, None, False, error or "empty/invalid")

        if last_valid is None:
            return None

        if (
            self.settings.market_data_cross_validate
            and last_valid.provider == "yahoo"
            and "statusinvest" in quotes_by_provider
        ):
            self._cross_validate(last_valid, quotes_by_provider["statusinvest"])
        elif (
            self.settings.market_data_cross_validate
            and last_valid.provider == "yahoo"
            and "statusinvest" in self.providers
        ):
            si = self.providers["statusinvest"]
            breaker = getattr(si, "circuit", None)
            limiter = getattr(si, "rate_limiter", None)
            if (breaker is None or breaker.allow()) and (limiter is None or limiter.allow_now()):
                started = utcnow()
                try:
                    other = si.get_quote(normalized.symbol)
                except Exception as exc:  # noqa: BLE001
                    other = None
                    logger.info("Cross-validate SI skipped: %s", exc)
                ended = utcnow()
                if other is not None and other.price:
                    self._cross_validate(last_valid, other)
                    self._log_provider(normalized.symbol, "statusinvest", started, ended, True, other.market_timestamp, other.is_stale, None)
                else:
                    self._log_provider(normalized.symbol, "statusinvest", started, ended, False, None, False, "cross-validate empty")

        self._store_quote(last_valid)
        return last_valid

    def get_historical_data(
        self,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> tuple[list[Bar], str]:
        normalized = normalize_ticker(ticker)
        for name in self.settings.provider_chain:
            provider = self.providers.get(name)
            if provider is None:
                continue
            started = utcnow()
            try:
                bars = provider.get_historical_data(normalized.symbol, start_date, end_date)
            except Exception as exc:  # noqa: BLE001
                self._log_provider(normalized.symbol, name, started, utcnow(), False, None, False, str(exc))
                continue
            if not bars or len(bars) < 5:
                self._log_provider(normalized.symbol, name, started, utcnow(), False, None, False, "insufficient history")
                continue
            self._log_provider(
                normalized.symbol,
                name,
                started,
                utcnow(),
                True,
                None,
                False,
                None,
            )
            self._persist_bars(normalized.symbol, bars, name)
            return bars, name
        local_bars = self._bars_from_db(normalized.symbol, start_date, end_date)
        return local_bars, "local"

    def get_asset_info(self, ticker: str) -> AssetInfo | None:
        normalized = normalize_ticker(ticker)
        for name in self.settings.provider_chain:
            provider = self.providers.get(name)
            if provider is None:
                continue
            try:
                info = provider.get_asset_info(normalized.symbol)
            except Exception as exc:  # noqa: BLE001
                logger.info("asset_info %s/%s: %s", name, normalized.symbol, exc)
                continue
            if info is not None:
                return info
        return None

    def _quote_usable(self, quote: Quote) -> bool:
        return quote is not None and quote.price is not None and quote.price > 0

    def _cached_quote(self, symbol: str) -> Quote | None:
        session = self._session()
        try:
            row = session.get(QuoteCache, symbol)
            if row is None:
                return None
            age = utcnow() - _aware(row.retrieved_at)
            if age.total_seconds() > self.settings.market_data_cache_ttl_seconds:
                return None
            payload = json.loads(row.payload_json) if row.payload_json else {}
            quote = Quote(
                ticker=symbol,
                provider_ticker=payload.get("provider_ticker", symbol),
                price=row.last_price,
                currency=payload.get("currency", "BRL"),
                market_timestamp=_aware(row.market_timestamp),
                retrieved_at=_aware(row.retrieved_at),
                provider=row.provider,
                is_stale=is_stale(row.market_timestamp, now_sp().date(), self.settings.market_data_max_age_days),
                source_kind="cache",
                open=payload.get("open"),
                high=payload.get("high"),
                low=payload.get("low"),
                close=payload.get("close"),
                volume=payload.get("volume"),
                warnings=list(payload.get("warnings") or []),
            )
            if quote.is_stale and "stale" not in quote.warnings:
                quote.warnings.append("stale")
            return quote
        finally:
            session.close()

    def _store_quote(self, quote: Quote) -> None:
        session = self._session()
        try:
            row = session.get(QuoteCache, quote.ticker) or QuoteCache(ticker=quote.ticker)
            row.last_price = quote.price
            row.market_timestamp = quote.market_timestamp
            row.retrieved_at = quote.retrieved_at
            row.provider = quote.provider
            row.is_stale = quote.is_stale
            row.payload_json = json.dumps(
                {
                    "provider_ticker": quote.provider_ticker,
                    "currency": quote.currency,
                    "open": quote.open,
                    "high": quote.high,
                    "low": quote.low,
                    "close": quote.close,
                    "volume": quote.volume,
                    "warnings": quote.warnings,
                }
            )
            session.merge(row)
            session.commit()
        finally:
            session.close()

    def _persist_bars(self, symbol: str, bars: list[Bar], provider: str) -> None:
        session = self._session()
        try:
            existing = {
                row.session_date
                for row in session.query(HistoricalBar.session_date).filter(HistoricalBar.ticker == symbol)
            }
            for bar in bars:
                if bar.date in existing:
                    continue
                session.add(
                    HistoricalBar(
                        ticker=symbol,
                        session_date=bar.date,
                        open=bar.open,
                        high=bar.high,
                        low=bar.low,
                        close=bar.close,
                        volume=bar.volume,
                        provider=provider,
                    )
                )
            session.commit()
        finally:
            session.close()
        root = Path(__file__).resolve().parents[3]
        directory = Path(self.settings.historical_dir)
        if not directory.is_absolute():
            directory = root / directory
        try:
            save_bars_csv(directory, symbol, bars)
        except OSError as exc:
            logger.info("Could not persist CSV for %s: %s", symbol, exc)

    def _bars_from_db(self, symbol: str, start_date: str | None, end_date: str | None) -> list[Bar]:
        session = self._session()
        try:
            query = session.query(HistoricalBar).filter(HistoricalBar.ticker == symbol)
            if start_date:
                query = query.filter(HistoricalBar.session_date >= start_date)
            if end_date:
                query = query.filter(HistoricalBar.session_date <= end_date)
            rows = query.order_by(HistoricalBar.session_date.asc()).all()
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

    def _cross_validate(self, primary: Quote, other: Quote) -> None:
        if primary.price <= 0 or other.price <= 0:
            return
        diff = abs(primary.price / other.price - 1.0) * 100
        if diff > self.settings.market_data_max_price_divergence_percent:
            warning = "WARNING_DATA_DIVERGENCE"
            primary.warnings.append(warning)
            logger.warning(
                "ticker=%s provider_1=%s price_1=%s provider_2=%s price_2=%s difference=%.4f timestamp=%s",
                primary.ticker,
                primary.provider,
                primary.price,
                other.provider,
                other.price,
                diff,
                utcnow().isoformat(),
            )

    def _log_provider(
        self,
        ticker: str,
        provider: str,
        request_ts: datetime,
        response_ts: datetime,
        success: bool,
        data_timestamp: datetime | None,
        stale: bool,
        error: str | None,
    ) -> None:
        latency = (response_ts - request_ts).total_seconds() * 1000
        session = self._session()
        try:
            session.add(
                ProviderLog(
                    ticker=ticker,
                    provider=provider,
                    request_timestamp=request_ts,
                    response_timestamp=response_ts,
                    latency_ms=latency,
                    success=success,
                    data_timestamp=data_timestamp,
                    is_stale=stale,
                    error=error,
                )
            )
            session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.info("Could not persist provider log: %s", exc)
            session.rollback()
        finally:
            session.close()


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
