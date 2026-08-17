from app.config import get_settings
from app.models.schemas import CycleSnapshot, PositionSnapshot, ScoreResult
from app.services.momentum_service import MomentumService
from app.services.recommendation_service import RecommendationService
from app.services.technical_indicators_service import TechnicalIndicatorsService
from tests.factories import PETR4_EXTENDED, PETR4_PM, make_bars


def test_never_sell_below_core():
    settings = get_settings()
    rec = RecommendationService(settings)
    tech = TechnicalIndicatorsService(settings).compute(make_bars(80, pattern="accel"))
    mom = MomentumService(settings).evaluate(tech)
    position = PositionSnapshot(
        has_position=True,
        quantity=10000,
        average_price=PETR4_PM,
        distance_from_avg=PETR4_EXTENDED / PETR4_PM - 1.0,
        core_quantity=8000,
        tactical_quantity=2000,
        max_sellable=2000,
        reference_quantity=10000,
    )
    sell = ScoreResult(score=88, band="realização tática forte", factors=[], interpretation="")
    qty = rec.scaled_sell_quantity(position, sell, mom)
    assert qty <= 2000
    assert 10000 - qty >= 8000


def test_rebuy_requires_cycle_drawdown():
    settings = get_settings()
    rec = RecommendationService(settings)
    tech = TechnicalIndicatorsService(settings).compute(make_bars(80, pattern="recovery"))
    mom = MomentumService(settings).evaluate(tech)
    position = PositionSnapshot(
        has_position=True,
        quantity=8000,
        average_price=PETR4_PM,
        distance_from_avg=0.5,
        potential_rebuy=2000,
        reference_quantity=10000,
        max_sellable=0,
    )
    buy = ScoreResult(score=78, band="compra/recompra tática forte", factors=[], interpretation="")
    shallow = CycleSnapshot(cycle_high=PETR4_EXTENDED, drawdown_from_high=-0.05, tactical_sold=2000)
    deep = CycleSnapshot(cycle_high=PETR4_EXTENDED, drawdown_from_high=-0.22, tactical_sold=2000)
    assert rec.scaled_rebuy_quantity(position, shallow, buy, mom) < rec.scaled_rebuy_quantity(position, deep, buy, mom)
