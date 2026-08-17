"""Facade: load data, compute indicators/scores, persist daily snapshot."""

from __future__ import annotations

import json
import logging

from app.config import Settings
from app.domain import format_datetime_br
from app.models.schemas import AnalysisResult, ScoreHistoryPoint
from app.persistence.database import ScoreSnapshot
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
from app.ticker import normalize_ticker

logger = logging.getLogger(__name__)


class AnalysisService:
    def __init__(
        self,
        settings: Settings,
        market_data: MarketDataService,
        historical: HistoricalDataService,
        technical: TechnicalIndicatorsService,
        momentum: MomentumService,
        positions: PositionAnalysisService,
        cycles: CycleService,
        scores: TacticalScoreService,
        recommendations: RecommendationService,
        fundamentals: FundamentalsService,
        backtest: BacktestService,
        session_factory,
    ):
        self.settings = settings
        self.market_data = market_data
        self.historical = historical
        self.technical = technical
        self.momentum = momentum
        self.positions = positions
        self.cycles = cycles
        self.scores = scores
        self.recommendations = recommendations
        self.fundamentals = fundamentals
        self.backtest = backtest
        self.session_factory = session_factory

    def analyze(self, ticker: str) -> AnalysisResult:
        symbol = normalize_ticker(ticker).symbol
        quote = self.market_data.get_quote(symbol)
        bars, hist_provider = self.historical.load(symbol)
        if quote is None and bars:
            from app.services.providers.local_provider import LocalProvider

            quote = LocalProvider(self.settings).get_quote(symbol)
            if quote:
                quote.warnings.append("historical_fallback")
        if quote is None:
            raise ValueError(f"Não foi possível obter cotação para {symbol}.")
        if not bars:
            raise ValueError(f"Não foi possível obter histórico para {symbol}.")

        technical = self.technical.compute(bars, quote.price)
        momentum = self.momentum.evaluate(technical)
        cycle_preview_sold = 0.0
        session = self.session_factory()
        try:
            from app.persistence.database import TacticalCycle

            open_cycle = (
                session.query(TacticalCycle)
                .filter(TacticalCycle.ticker == symbol, TacticalCycle.status == "open")
                .order_by(TacticalCycle.id.desc())
                .first()
            )
            if open_cycle:
                cycle_preview_sold = open_cycle.tactical_sold or 0.0
        finally:
            session.close()
        position = self.positions.analyze(symbol, quote.price, bars, cycle_preview_sold)
        cycle = self.cycles.update(symbol, quote.price, bars[-1].date, position)
        buy = self.scores.buy_score(technical, momentum, position, cycle)
        sell = self.scores.sell_score(technical, momentum, position, cycle)
        info = None
        try:
            info = self.market_data.get_asset_info(symbol)
        except Exception as exc:  # noqa: BLE001
            logger.info("Fundamentals skipped for %s: %s", symbol, exc)
        fundamentals = self.fundamentals.from_asset_info(info)
        recommendation = self.recommendations.recommend(buy, sell, position, cycle, momentum, fundamentals)
        using_cache = "cache" in quote.warnings or quote.source_kind == "cache"
        using_hist = quote.provider == "local" or "historical_fallback" in quote.warnings
        result = AnalysisResult(
            ticker=symbol,
            quote=quote,
            technical=technical,
            momentum=momentum,
            position=position,
            cycle=cycle,
            buy=buy,
            sell=sell,
            recommendation=recommendation,
            fundamentals=fundamentals,
            data_updated_at_label=format_datetime_br(quote.market_timestamp),
            using_cache=using_cache,
            using_historical_fallback=using_hist,
        )
        self._persist_snapshot(result, bars[-1].date)
        return result

    def history(self, ticker: str) -> list[ScoreHistoryPoint]:
        symbol = normalize_ticker(ticker).symbol
        session = self.session_factory()
        try:
            rows = (
                session.query(ScoreSnapshot)
                .filter(ScoreSnapshot.ticker == symbol)
                .order_by(ScoreSnapshot.session_date.asc())
                .all()
            )
            return [
                ScoreHistoryPoint(
                    session_date=row.session_date,
                    buy_score=row.buy_score,
                    sell_score=row.sell_score,
                    price=row.price,
                    mm20=row.mm20,
                    mm50=row.mm50,
                    mm120=row.mm120,
                    mm200=row.mm200,
                    avg_price=row.avg_price,
                    high_252=row.high_252,
                    cycle_high=row.cycle_high,
                    action=row.action,
                )
                for row in rows
            ]
        finally:
            session.close()

    def run_backtest(self, ticker: str):
        symbol = normalize_ticker(ticker).symbol
        bars, _ = self.historical.load(symbol)
        return self.backtest.run(symbol, bars)

    def _persist_snapshot(self, result: AnalysisResult, session_date: str) -> None:
        mas = result.technical.moving_averages
        session = self.session_factory()
        try:
            existing = (
                session.query(ScoreSnapshot)
                .filter(ScoreSnapshot.ticker == result.ticker, ScoreSnapshot.session_date == session_date)
                .first()
            )
            payload = result.model_dump(mode="json")
            row = existing or ScoreSnapshot(ticker=result.ticker, session_date=session_date)
            row.buy_score = result.buy.score
            row.sell_score = result.sell.score
            row.price = result.quote.price
            row.mm20 = mas.get("mm20").value if mas.get("mm20") else None
            row.mm50 = mas.get("mm50").value if mas.get("mm50") else None
            row.mm120 = mas.get("mm120").value if mas.get("mm120") else None
            row.mm200 = mas.get("mm200").value if mas.get("mm200") else None
            row.avg_price = result.position.average_price
            row.high_20 = result.technical.highs.get("20d")
            row.high_60 = result.technical.highs.get("60d")
            row.high_252 = result.technical.highs.get("252d")
            row.cycle_high = result.cycle.cycle_high
            row.action = result.recommendation.action
            row.payload_json = json.dumps(payload, default=str)
            session.merge(row)
            session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.info("Could not persist score snapshot: %s", exc)
            session.rollback()
        finally:
            session.close()
