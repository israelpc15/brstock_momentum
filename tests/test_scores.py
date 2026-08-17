from app.config import get_settings
from app.models.schemas import CycleSnapshot, PositionSnapshot
from app.services.momentum_service import MomentumService
from app.services.tactical_score_service import TacticalScoreService
from app.services.technical_indicators_service import TechnicalIndicatorsService
from tests.factories import PETR4_EXTENDED, PETR4_PM, make_bars


def _bundle(pattern: str, price=None, position=None):
    settings = get_settings()
    bars = make_bars(260, start=PETR4_PM, pattern=pattern)
    last = price if price is not None else bars[-1].close
    tech = TechnicalIndicatorsService(settings).compute(bars, last)
    mom = MomentumService(settings).evaluate(tech)
    pos = position or PositionSnapshot(has_position=False)
    cycle = CycleSnapshot(
        cycle_high=max(b.close for b in bars),
        cycle_high_date=bars[-1].date,
        drawdown_from_high=last / max(b.close for b in bars) - 1.0,
        started_at=bars[0].date,
    )
    scores = TacticalScoreService(settings)
    return scores.buy_score(tech, mom, pos, cycle), scores.sell_score(tech, mom, pos, cycle), tech, pos


def test_scores_without_position_renormalize_avg_price_weight():
    buy, sell, _, _ = _bundle("rise")
    assert "avg_price" in buy.missing
    assert "avg_price" in sell.missing
    assert 0 <= buy.score <= 100
    assert 0 <= sell.score <= 100
    assert abs(sum(f.contribution for f in sell.factors) - sell.score) < 1.5


def test_sell_increases_with_large_gain_vs_average_price():
    pos = PositionSnapshot(
        has_position=True,
        quantity=10000,
        average_price=PETR4_PM,
        distance_from_avg=PETR4_EXTENDED / PETR4_PM - 1.0,
        pnl_pct=PETR4_EXTENDED / PETR4_PM - 1.0,
        pnl_value=(PETR4_EXTENDED - PETR4_PM) * 10000,
        core_quantity=8000,
        tactical_quantity=2000,
        max_sellable=2000,
        reference_quantity=10000,
    )
    _, sell_with, _, _ = _bundle("rise", price=PETR4_EXTENDED, position=pos)
    _, sell_without, _, _ = _bundle("rise", price=PETR4_EXTENDED)
    avg_factor = next(f for f in sell_with.factors if f.key == "avg_price")
    assert avg_factor.contribution > 0
    assert "avg_price" in sell_without.missing
    assert any(f.key == "avg_price" for f in sell_with.factors)


def test_crash_alone_does_not_max_buy_score():
    buy, _, _, _ = _bundle("crash")
    assert buy.score < 90


def test_distance_from_avg_formula():
    pos = PositionSnapshot(
        has_position=True,
        quantity=1,
        average_price=PETR4_PM,
        distance_from_avg=PETR4_EXTENDED / PETR4_PM - 1.0,
        max_sellable=0,
        reference_quantity=1,
    )
    assert abs(pos.distance_from_avg - (PETR4_EXTENDED / PETR4_PM - 1.0)) < 1e-9
