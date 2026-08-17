import pytest

from app.config import get_settings
from app.services.technical_indicators_service import TechnicalIndicatorsService
from tests.factories import PETR4_MM120, PETR4_PRICE, make_bars


def test_sma_on_flat_series():
    bars = make_bars(50, start=PETR4_PRICE, pattern="flat")
    snap = TechnicalIndicatorsService(get_settings()).compute(bars, PETR4_PRICE)
    assert snap.moving_averages["mm20"].value == pytest.approx(PETR4_PRICE)
    assert snap.moving_averages["mm20"].distance_pct == pytest.approx(0.0)
    assert snap.returns["20d"] == pytest.approx(0.0)


def test_distance_from_ma_example():
    bars = make_bars(130, start=PETR4_MM120, pattern="flat")
    snap = TechnicalIndicatorsService(get_settings()).compute(bars, PETR4_PRICE)
    mm120 = snap.moving_averages["mm120"]
    assert mm120.value == pytest.approx(PETR4_MM120)
    assert mm120.distance_pct == pytest.approx(PETR4_PRICE / PETR4_MM120 - 1.0, rel=1e-4)


def test_insufficient_history_is_flagged():
    bars = make_bars(10, pattern="flat")
    snap = TechnicalIndicatorsService(get_settings()).compute(bars)
    assert snap.returns["20d"] is None
    assert snap.moving_averages["mm50"].insufficient_data is True
    assert "mm200" in "".join(snap.insufficient) or snap.moving_averages["mm200"].value is None


def test_period_return_uses_available_bars():
    bars = make_bars(25, start=PETR4_PRICE, pattern="rise")
    snap = TechnicalIndicatorsService(get_settings()).compute(bars)
    assert snap.returns["20d"] is not None
    assert snap.returns["20d"] > 0
    assert snap.returns["60d"] is None
