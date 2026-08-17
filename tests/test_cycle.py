from app.config import get_settings
from app.services.cycle_service import CycleService
from app.persistence.database import get_session_factory
from app.models.schemas import PositionSnapshot
from tests.factories import PETR4, PETR4_EXTENDED, PETR4_PM


def test_cycle_tracks_high_and_drawdown():
    service = CycleService(get_settings(), get_session_factory())
    pos = PositionSnapshot(has_position=True, quantity=100, average_price=PETR4_PM, first_buy_date="2024-01-02")
    first = service.update(PETR4, 22.00, "2024-02-01", pos)
    peak = service.update(PETR4, PETR4_EXTENDED, "2024-06-01", pos)
    drop = service.update(PETR4, 29.50, "2024-07-01", pos)
    assert peak.cycle_high == PETR4_EXTENDED
    assert abs(drop.drawdown_from_high - (29.50 / PETR4_EXTENDED - 1)) < 1e-9
    assert first.cycle_high >= 22.00
