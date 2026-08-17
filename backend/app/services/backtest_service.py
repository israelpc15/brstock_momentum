"""Backtest of five strategies on the same engine, without look-ahead."""

from __future__ import annotations

import math

from app.config import Settings
from app.models.schemas import (
    BacktestMetrics,
    BacktestResult,
    Bar,
    CycleSnapshot,
    PositionSnapshot,
)
from app.services.momentum_service import MomentumService
from app.services.recommendation_service import RecommendationService
from app.services.tactical_score_service import TacticalScoreService
from app.services.technical_indicators_service import TechnicalIndicatorsService


STRATEGIES = (
    "buy_hold",
    "avg_price",
    "momentum",
    "momentum_avg_price",
    "core_tactical",
)


class BacktestService:
    def __init__(
        self,
        settings: Settings,
        technical: TechnicalIndicatorsService,
        momentum: MomentumService,
        scores: TacticalScoreService,
        recommendations: RecommendationService,
    ):
        self.settings = settings
        self.technical = technical
        self.momentum = momentum
        self.scores = scores
        self.recommendations = recommendations

    def run(self, ticker: str, bars: list[Bar], strategies: list[str] | None = None) -> BacktestResult:
        names = strategies or list(STRATEGIES)
        notes = [
            "Parâmetros não foram otimizados sobre o histórico.",
            "Sinais usam apenas barras até o pregão corrente (sem look-ahead).",
            "Custos e impostos são estimativas configuráveis, não cálculo fiscal oficial.",
        ]
        if len(bars) < 30:
            return BacktestResult(
                ticker=ticker,
                initial_cash=self.settings.backtest_initial_cash,
                start=bars[0].date if bars else None,
                end=bars[-1].date if bars else None,
                strategies=[],
                notes=notes + ["Histórico insuficiente para backtest."],
            )
        results = [self._simulate(name, bars) for name in names]
        return BacktestResult(
            ticker=ticker,
            initial_cash=self.settings.backtest_initial_cash,
            start=bars[0].date,
            end=bars[-1].date,
            strategies=results,
            notes=notes,
        )

    def _simulate(self, strategy: str, bars: list[Bar]) -> BacktestMetrics:
        cash = self.settings.backtest_initial_cash
        qty = 0.0
        avg = None
        cost_basis_qty = 0.0
        first_price = bars[0].close
        qty, cash, avg, fees0 = self._buy(qty, cash, avg, first_price, cash / first_price)
        costs = fees0
        taxes = 0.0
        trades = 1
        closed: list[float] = []
        equity_curve: list[float] = []
        turnover = 0.0
        reference = qty
        sold_tactical = 0.0
        cycle_high = first_price
        peak_equity = cash + qty * first_price

        min_start = 60
        for i, bar in enumerate(bars):
            price = bar.close
            cycle_high = max(cycle_high, price)
            if i >= min_start and strategy != "buy_hold":
                window = bars[: i + 1]
                tech = self.technical.compute(window, price)
                mom = self.momentum.evaluate(tech)
                position = _synthetic_position(
                    qty, avg, price, reference, self.settings.core_percent, sold_tactical, window
                )
                cycle = CycleSnapshot(
                    cycle_high=cycle_high,
                    cycle_high_date=bar.date,
                    drawdown_from_high=price / cycle_high - 1.0,
                    started_at=bars[0].date,
                    tactical_sold=sold_tactical,
                )
                buy = self.scores.buy_score(tech, mom, position, cycle)
                sell = self.scores.sell_score(tech, mom, position, cycle)
                rec = self.recommendations.recommend(buy, sell, position, cycle, mom)

                do_sell = False
                do_buy = False
                sell_qty = 0.0
                buy_qty = 0.0
                if strategy == "avg_price":
                    sell_qty = self.recommendations.scaled_sell_quantity(position, sell, mom)
                    do_sell = sell_qty > 0 and (position.distance_from_avg or 0) >= 0.50
                    if sold_tactical > 0 and (cycle.drawdown_from_high or 0) <= -0.15:
                        buy_qty = min(sold_tactical, rec.scaled_rebuy_quantity or sold_tactical * 0.25)
                        do_buy = buy_qty > 0
                elif strategy == "momentum":
                    do_sell = sell.score >= 60 and qty > 0
                    sell_qty = qty * 0.20 if do_sell else 0.0
                    do_buy = buy.score >= 60 and cash > 0
                    buy_qty = (cash * 0.25 / price) if do_buy else 0.0
                elif strategy == "momentum_avg_price":
                    sell_qty = rec.scaled_sell_quantity
                    do_sell = sell.score >= 60 and sell_qty > 0
                    buy_qty = rec.scaled_rebuy_quantity
                    do_buy = buy.score >= 60 and buy_qty > 0 and cash > buy_qty * price
                else:  # core_tactical
                    sell_qty = rec.scaled_sell_quantity
                    do_sell = rec.action in {"REALIZAÇÃO PARCIAL", "REALIZAÇÃO FORTE"} and sell_qty > 0
                    buy_qty = rec.scaled_rebuy_quantity
                    do_buy = rec.action in {"COMPRA TÁTICA", "RECOMPRA TÁTICA"} and buy_qty > 0

                if do_sell and sell_qty > 0:
                    sell_qty = min(sell_qty, qty)
                    floor = reference * self.settings.core_percent if strategy == "core_tactical" else 0.0
                    sell_qty = min(sell_qty, max(0.0, qty - floor))
                    if sell_qty > 0:
                        pnl = (price - (avg or price)) * sell_qty
                        tax = max(0.0, pnl) * self.settings.backtest_tax_rate
                        qty, cash, avg, fee = self._sell(qty, cash, avg, price, sell_qty)
                        costs += fee
                        taxes += tax
                        cash -= tax
                        trades += 1
                        turnover += sell_qty * price
                        sold_tactical += sell_qty
                        closed.append(pnl - fee - tax)

                if do_buy and buy_qty > 0 and cash > 0:
                    spend = min(cash, buy_qty * price)
                    buy_qty = spend / price if price else 0
                    if buy_qty > 0:
                        qty, cash, avg, fee = self._buy(qty, cash, avg, price, buy_qty)
                        costs += fee
                        trades += 1
                        turnover += buy_qty * price
                        sold_tactical = max(0.0, sold_tactical - buy_qty)

            equity = cash + qty * price
            equity_curve.append(equity)
            peak_equity = max(peak_equity, equity)

        final_equity = equity_curve[-1] if equity_curve else cash
        total_return = final_equity / self.settings.backtest_initial_cash - 1.0
        years = max((len(bars) / 252.0), 1e-6)
        cagr = (final_equity / self.settings.backtest_initial_cash) ** (1 / years) - 1.0 if final_equity > 0 else None
        vol = _vol(equity_curve)
        max_dd = _max_drawdown(equity_curve)
        wins = [x for x in closed if x > 0]
        losses = [x for x in closed if x <= 0]
        win_rate = len(wins) / len(closed) if closed else None
        return BacktestMetrics(
            strategy=strategy,
            final_equity=round(final_equity, 2),
            total_return=round(total_return, 4),
            cagr=round(cagr, 4) if cagr is not None else None,
            volatility=round(vol, 4) if vol is not None else None,
            max_drawdown=round(max_dd, 4) if max_dd is not None else None,
            trades=trades,
            win_rate=round(win_rate, 4) if win_rate is not None else None,
            avg_win=round(sum(wins) / len(wins), 2) if wins else None,
            avg_loss=round(sum(losses) / len(losses), 2) if losses else None,
            turnover=round(turnover, 2),
            costs=round(costs, 2),
            taxes=round(taxes, 2),
        )

    def _buy(self, qty, cash, avg, price, buy_qty) -> tuple[float, float, float | None, float]:
        fee = price * buy_qty * (self.settings.backtest_cost_bps / 10000.0)
        spend = price * buy_qty + fee
        if spend > cash and price > 0:
            buy_qty = max(0.0, (cash - fee) / price)
            fee = price * buy_qty * (self.settings.backtest_cost_bps / 10000.0)
            spend = price * buy_qty + fee
        if buy_qty <= 0:
            return qty, cash, avg, 0.0
        if qty <= 0 or avg is None:
            avg = price
            qty = buy_qty
        else:
            avg = (avg * qty + price * buy_qty) / (qty + buy_qty)
            qty += buy_qty
        return qty, cash - spend, avg, fee

    def _sell(self, qty, cash, avg, price, sell_qty) -> tuple[float, float, float | None, float]:
        sell_qty = min(sell_qty, qty)
        fee = price * sell_qty * (self.settings.backtest_cost_bps / 10000.0)
        cash += price * sell_qty - fee
        qty -= sell_qty
        if qty <= 0:
            avg = None
            qty = 0.0
        return qty, cash, avg, fee


def _synthetic_position(
    qty: float,
    avg: float | None,
    price: float,
    reference: float,
    core_percent: float,
    tactical_sold: float,
    bars: list[Bar],
) -> PositionSnapshot:
    if qty <= 0 or avg is None:
        return PositionSnapshot(has_position=False, potential_rebuy=tactical_sold, reference_quantity=reference)
    core_qty = reference * core_percent
    return PositionSnapshot(
        has_position=True,
        quantity=qty,
        average_price=avg,
        distance_from_avg=price / avg - 1.0,
        pnl_pct=price / avg - 1.0,
        pnl_value=(price - avg) * qty,
        high_since_entry=max(b.close for b in bars),
        return_since_entry=price / bars[0].close - 1.0,
        first_buy_date=bars[0].date,
        core_quantity=core_qty,
        tactical_quantity=max(0.0, qty - core_qty),
        max_sellable=max(0.0, qty - core_qty),
        potential_rebuy=tactical_sold,
        reference_quantity=reference,
    )


def _vol(curve: list[float]) -> float | None:
    if len(curve) < 3:
        return None
    rets = []
    for i in range(1, len(curve)):
        if curve[i - 1] <= 0:
            continue
        rets.append(math.log(curve[i] / curve[i - 1]))
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252)


def _max_drawdown(curve: list[float]) -> float | None:
    if not curve:
        return None
    peak = curve[0]
    max_dd = 0.0
    for value in curve:
        peak = max(peak, value)
        if peak > 0:
            max_dd = min(max_dd, value / peak - 1.0)
    return max_dd
