"""Composition root."""

from __future__ import annotations

from functools import lru_cache

from app.config import Settings, get_settings
from app.persistence.database import get_session_factory, init_db
from app.services.analysis_service import AnalysisService
from app.services.backtest_service import BacktestService
from app.services.cycle_service import CycleService
from app.services.fundamentals_service import FundamentalsService
from app.services.historical_data_service import HistoricalDataService
from app.services.market_data_service import MarketDataService
from app.services.momentum_service import MomentumService
from app.services.position_analysis_service import PositionAnalysisService
from app.services.recommendation_service import RecommendationService
from app.services.tactical_score_service import TacticalScoreService
from app.services.technical_indicators_service import TechnicalIndicatorsService


@lru_cache(maxsize=1)
def build_analysis_service() -> AnalysisService:
    init_db()
    settings = get_settings()
    session_factory = get_session_factory()
    market = MarketDataService(settings, session_factory)
    historical = HistoricalDataService(market)
    technical = TechnicalIndicatorsService(settings)
    momentum = MomentumService(settings)
    positions = PositionAnalysisService(settings, session_factory)
    cycles = CycleService(settings, session_factory)
    scores = TacticalScoreService(settings)
    recommendations = RecommendationService(settings)
    fundamentals = FundamentalsService()
    backtest = BacktestService(settings, technical, momentum, scores, recommendations)
    return AnalysisService(
        settings,
        market,
        historical,
        technical,
        momentum,
        positions,
        cycles,
        scores,
        recommendations,
        fundamentals,
        backtest,
        session_factory,
    )


def get_analysis_service() -> AnalysisService:
    return build_analysis_service()


def get_position_service() -> PositionAnalysisService:
    return get_analysis_service().positions
