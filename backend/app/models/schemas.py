"""API and domain schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Quote(BaseModel):
    ticker: str
    provider_ticker: str
    price: float
    currency: str = "BRL"
    market_timestamp: datetime
    retrieved_at: datetime
    provider: str
    is_stale: bool = False
    source_kind: str = "live"
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: float | None = None
    warnings: list[str] = Field(default_factory=list)


class Bar(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    volume: float | None = None


class MovingAverageSnapshot(BaseModel):
    period: int
    value: float | None
    distance_pct: float | None
    slope_pct: float | None
    price_above: bool | None
    insufficient_data: bool = False


class TechnicalSnapshot(BaseModel):
    price: float
    returns: dict[str, float | None]
    highs: dict[str, float | None]
    lows: dict[str, float | None]
    drawdowns: dict[str, float | None]
    distance_from_lows: dict[str, float | None]
    moving_averages: dict[str, MovingAverageSnapshot]
    crosses: list[str]
    volatility: float | None
    up_streak: int
    down_streak: int
    insufficient: list[str]


class AccelerationSnapshot(BaseModel):
    return_short: float | None
    implied_short_from_medium: float | None
    implied_short_from_long: float | None
    excess_vs_medium: float | None
    excess_vs_long: float | None
    ratio_vs_medium: float | None
    significant: bool = False


class MomentumSnapshot(BaseModel):
    regime: str
    regime_label: str
    momentum_label: str
    trend_label: str
    extension_label: str
    acceleration: AccelerationSnapshot
    notes: list[str]


class PositionSnapshot(BaseModel):
    has_position: bool
    quantity: float = 0.0
    average_price: float | None = None
    distance_from_avg: float | None = None
    pnl_pct: float | None = None
    pnl_value: float | None = None
    high_since_entry: float | None = None
    return_since_entry: float | None = None
    first_buy_date: str | None = None
    core_quantity: float = 0.0
    tactical_quantity: float = 0.0
    max_sellable: float = 0.0
    potential_rebuy: float = 0.0
    reference_quantity: float = 0.0


class CycleSnapshot(BaseModel):
    cycle_high: float | None = None
    cycle_high_date: str | None = None
    drawdown_from_high: float | None = None
    started_at: str | None = None
    tactical_sold: float = 0.0


class ScoreFactor(BaseModel):
    key: str
    label: str
    value: float | None = None
    contribution: float
    detail: str


class ScoreResult(BaseModel):
    score: float
    band: str
    factors: list[ScoreFactor]
    interpretation: str
    missing: list[str] = Field(default_factory=list)


class FundamentalsContext(BaseModel):
    revenue_growth: float | None = None
    earnings_growth: float | None = None
    roe: float | None = None
    margin: float | None = None
    debt: float | None = None
    pe: float | None = None
    ev_ebitda: float | None = None
    dividend_yield: float | None = None
    source: str | None = None
    notes: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    action: str
    scaled_sell_quantity: float = 0.0
    scaled_rebuy_quantity: float = 0.0
    reasons: list[str]
    disclaimer: str
    fundamentals_note: str | None = None


class AnalysisResult(BaseModel):
    ticker: str
    quote: Quote
    technical: TechnicalSnapshot
    momentum: MomentumSnapshot
    position: PositionSnapshot
    cycle: CycleSnapshot
    buy: ScoreResult
    sell: ScoreResult
    recommendation: Recommendation
    fundamentals: FundamentalsContext | None = None
    data_updated_at_label: str
    using_cache: bool = False
    using_historical_fallback: bool = False


class TradeIn(BaseModel):
    side: str
    quantity: float
    price: float
    traded_at: datetime | None = None


class HoldingIn(BaseModel):
    ticker: str
    quantity: float | None = None
    average_price: float | None = None


class HoldingOut(BaseModel):
    ticker: str
    analysis: AnalysisResult | None = None
    error: str | None = None


class ScoreHistoryPoint(BaseModel):
    session_date: str
    buy_score: float
    sell_score: float
    price: float
    mm20: float | None = None
    mm50: float | None = None
    mm120: float | None = None
    mm200: float | None = None
    avg_price: float | None = None
    high_252: float | None = None
    cycle_high: float | None = None
    action: str | None = None


class BacktestMetrics(BaseModel):
    strategy: str
    final_equity: float
    total_return: float
    cagr: float | None
    volatility: float | None
    max_drawdown: float | None
    trades: int
    win_rate: float | None
    avg_win: float | None
    avg_loss: float | None
    turnover: float
    costs: float
    taxes: float


class BacktestResult(BaseModel):
    ticker: str
    initial_cash: float
    start: str | None
    end: str | None
    strategies: list[BacktestMetrics]
    notes: list[str]


class AssetInfo(BaseModel):
    ticker: str
    name: str | None = None
    extras: dict[str, Any] = Field(default_factory=dict)
