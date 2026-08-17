from datetime import datetime, timezone

from app.config import get_settings
from app.models.schemas import Bar, Quote
from app.persistence.database import get_session_factory
from app.services.market_data_service import MarketDataService
from app.services.providers.base import MarketDataProvider
from app.ticker import normalize_ticker
from tests.factories import PETR4, PETR4_PRICE


class FakeProvider(MarketDataProvider):
    def __init__(self, name: str, price: float | None, bars: list[Bar] | None = None):
        self.name = name
        self.price = price
        self.bars = bars
        self.quote_calls = 0

    def get_quote(self, ticker: str):
        self.quote_calls += 1
        if self.price is None:
            return None
        symbol = normalize_ticker(ticker).symbol
        ts = datetime(2026, 8, 17, 17, 30, tzinfo=timezone.utc)
        return Quote(
            ticker=symbol,
            provider_ticker=f"{symbol}.SA",
            price=self.price,
            market_timestamp=ts,
            retrieved_at=ts,
            provider=self.name,
            close=self.price,
        )

    def get_historical_data(self, ticker, start_date=None, end_date=None):
        return self.bars


def test_fallback_when_primary_empty():
    yahoo = FakeProvider("yahoo", None)
    local = FakeProvider("local", PETR4_PRICE, [Bar(date="2026-08-17", close=PETR4_PRICE)])
    settings = get_settings()
    service = MarketDataService(
        settings,
        get_session_factory(),
        providers={"yahoo": yahoo, "statusinvest": FakeProvider("statusinvest", None), "local": local},
    )
    quote = service.get_quote(PETR4, allow_cache=False)
    assert quote is not None
    assert quote.provider == "local"
    assert quote.ticker == PETR4
    assert quote.price == PETR4_PRICE


def test_cache_avoids_second_provider_call():
    yahoo = FakeProvider("yahoo", 32.50)
    settings = get_settings()
    service = MarketDataService(
        settings,
        get_session_factory(),
        providers={
            "yahoo": yahoo,
            "statusinvest": FakeProvider("statusinvest", None),
            "local": FakeProvider("local", None),
        },
    )
    first = service.get_quote(PETR4, allow_cache=False)
    second = service.get_quote(PETR4, allow_cache=True)
    assert first.price == 32.50
    assert second.source_kind == "cache"
    assert yahoo.quote_calls == 1


def test_divergence_warning():
    yahoo = FakeProvider("yahoo", PETR4_PRICE)
    si = FakeProvider("statusinvest", 38.00)
    settings = get_settings()
    service = MarketDataService(
        settings,
        get_session_factory(),
        providers={"yahoo": yahoo, "statusinvest": si, "local": FakeProvider("local", None)},
    )
    quote = service.get_quote(PETR4, allow_cache=False)
    assert "WARNING_DATA_DIVERGENCE" in quote.warnings
