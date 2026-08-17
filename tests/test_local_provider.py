from pathlib import Path

from app.config import get_settings
from app.services.providers.local_provider import LocalProvider, save_bars_csv
from tests.factories import PETR4, PETR4_PRICE, make_bars


def test_local_provider_reads_csv(tmp_path: Path, monkeypatch):
    bars = make_bars(30, start=PETR4_PRICE, pattern="flat")
    save_bars_csv(tmp_path, PETR4, bars)
    monkeypatch.setenv("HISTORICAL_DIR", str(tmp_path))
    get_settings.cache_clear()
    settings = get_settings()
    provider = LocalProvider(settings, extra_dirs=[tmp_path])
    loaded = provider.get_historical_data(PETR4)
    quote = provider.get_quote(PETR4)
    assert loaded is not None
    assert len(loaded) == 30
    assert quote.ticker == PETR4
    assert quote.price == bars[-1].close
    assert quote.provider == "local"
    assert quote.source_kind == "historical"
