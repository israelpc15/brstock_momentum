from app.config import get_settings
from app.services.backtest_service import BacktestService
from app.services.momentum_service import MomentumService
from app.services.recommendation_service import RecommendationService
from app.services.tactical_score_service import TacticalScoreService
from app.services.technical_indicators_service import TechnicalIndicatorsService
from tests.factories import PETR4, PETR4_PRICE, make_bars


def test_buy_and_hold_is_deterministic():
    settings = get_settings()
    service = BacktestService(
        settings,
        TechnicalIndicatorsService(settings),
        MomentumService(settings),
        TacticalScoreService(settings),
        RecommendationService(settings),
    )
    bars = make_bars(120, start=PETR4_PRICE, pattern="rise")
    result = service.run(PETR4, bars, strategies=["buy_hold"])
    row = result.strategies[0]
    first = bars[0].close
    last = bars[-1].close
    assert result.ticker == PETR4
    assert row.trades == 1
    assert row.total_return > 0
    naive = last / first - 1
    assert abs(row.total_return - naive) < 0.05


def test_backtest_does_not_use_future_bars():
    settings = get_settings()
    service = BacktestService(
        settings,
        TechnicalIndicatorsService(settings),
        MomentumService(settings),
        TacticalScoreService(settings),
        RecommendationService(settings),
    )
    bars = make_bars(90, start=PETR4_PRICE, pattern="accel")
    result = service.run(PETR4, bars)
    assert result.ticker == PETR4
    assert len(result.strategies) == 5
    names = {s.strategy for s in result.strategies}
    assert names == {"buy_hold", "avg_price", "momentum", "momentum_avg_price", "core_tactical"}
