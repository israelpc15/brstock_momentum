from datetime import datetime, timezone

from app.config import get_settings
from app.persistence.database import get_session_factory
from app.services.position_analysis_service import PositionAnalysisService
from tests.factories import PETR4, PETR4_EXTENDED, PETR4_PM, make_bars


def test_average_price_comes_from_trades_not_quote():
    settings = get_settings()
    service = PositionAnalysisService(settings, get_session_factory())
    service.add_trade(PETR4, "buy", 100, PETR4_PM, datetime(2024, 1, 10, tzinfo=timezone.utc))
    service.add_trade(PETR4, "buy", 100, 21.50, datetime(2024, 2, 10, tzinfo=timezone.utc))
    bars = make_bars(80, start=PETR4_EXTENDED, pattern="flat")
    snap = service.analyze(PETR4, PETR4_EXTENDED, bars)
    expected_pm = (PETR4_PM + 21.50) / 2
    assert snap.has_position
    assert abs(snap.average_price - expected_pm) < 1e-9
    assert abs(snap.distance_from_avg - (PETR4_EXTENDED / expected_pm - 1)) < 1e-9
    assert snap.average_price != PETR4_EXTENDED


def test_sell_does_not_change_average_price():
    settings = get_settings()
    service = PositionAnalysisService(settings, get_session_factory())
    ts = datetime(2024, 1, 10, tzinfo=timezone.utc)
    service.add_trade(PETR4, "buy", 10000, PETR4_PM, ts)
    service.add_trade(PETR4, "sell", 2000, 35.00, ts)
    snap = service.analyze(PETR4, PETR4_EXTENDED, make_bars(40, pattern="flat"))
    assert snap.quantity == 8000
    assert abs(snap.average_price - PETR4_PM) < 1e-9


def test_core_floor_caps_tactical_sell():
    settings = get_settings()
    service = PositionAnalysisService(settings, get_session_factory())
    service.add_trade(PETR4, "buy", 10000, PETR4_PM, datetime(2024, 1, 10, tzinfo=timezone.utc))
    snap = service.analyze(PETR4, PETR4_EXTENDED, make_bars(40, pattern="flat"))
    assert snap.core_quantity == 8000
    assert snap.max_sellable == 2000
    assert snap.max_sellable == snap.quantity * settings.tactical_percent
