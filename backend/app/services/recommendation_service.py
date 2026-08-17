"""Tactical action from scores, core floor and scaled sell/rebuy ladders."""

from __future__ import annotations

from app.config import Settings
from app.models.schemas import (
    CycleSnapshot,
    FundamentalsContext,
    MomentumSnapshot,
    PositionSnapshot,
    Recommendation,
    ScoreResult,
)


DISCLAIMER = (
    "Isto não é recomendação financeira definitiva nem ordem automática de compra ou venda. "
    "Os scores descrevem condições táticas estatísticas com base em dados históricos."
)


class RecommendationService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def recommend(
        self,
        buy: ScoreResult,
        sell: ScoreResult,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
        momentum: MomentumSnapshot,
        fundamentals: FundamentalsContext | None = None,
    ) -> Recommendation:
        scaled_sell = self.scaled_sell_quantity(position, sell, momentum)
        scaled_rebuy = self.scaled_rebuy_quantity(position, cycle, buy, momentum)
        action, reasons = self._action(buy, sell, position, cycle, scaled_sell, scaled_rebuy)
        fund_note = _fundamentals_note(sell, buy, fundamentals)
        if fund_note:
            reasons.append(fund_note)
        return Recommendation(
            action=action,
            scaled_sell_quantity=round(scaled_sell, 0),
            scaled_rebuy_quantity=round(scaled_rebuy, 0),
            reasons=reasons,
            disclaimer=DISCLAIMER,
            fundamentals_note=fund_note,
        )

    def scaled_sell_quantity(
        self,
        position: PositionSnapshot,
        sell: ScoreResult,
        momentum: MomentumSnapshot,
    ) -> float:
        if not position.has_position or position.max_sellable <= 0:
            return 0.0
        if sell.score < 40:
            return 0.0
        distance = position.distance_from_avg or 0.0
        cumulative = 0.0
        for step in self.settings.sell_ladder:
            if distance >= step["gain"]:
                cumulative += step["fraction"]
        if not momentum.acceleration.significant:
            cumulative *= 0.6
        if sell.score >= 75:
            cumulative = max(cumulative, 0.10)
        if sell.score >= 90:
            cumulative = max(cumulative, 0.15)
        qty = position.reference_quantity * cumulative
        return max(0.0, min(qty, position.max_sellable))

    def scaled_rebuy_quantity(
        self,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
        buy: ScoreResult,
        momentum: MomentumSnapshot,
    ) -> float:
        if buy.score < 40:
            return 0.0
        dd = cycle.drawdown_from_high
        if dd is None:
            return 0.0
        fraction = 0.0
        for step in self.settings.rebuy_ladder:
            if dd <= step["drawdown"]:
                fraction += step["fraction"]
        if buy.score < 60:
            fraction *= 0.5
        if momentum.regime not in {"recovery_after_drop", "gradual_decline"} and buy.score < 75:
            fraction *= 0.7
        base = position.potential_rebuy if position.potential_rebuy > 0 else position.reference_quantity * self.settings.tactical_percent
        return max(0.0, base * fraction)

    def _action(
        self,
        buy: ScoreResult,
        sell: ScoreResult,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
        scaled_sell: float,
        scaled_rebuy: float,
    ) -> tuple[str, list[str]]:
        reasons: list[str] = []
        dd = cycle.drawdown_from_high
        if sell.score >= 75 and scaled_sell > 0:
            reasons.append(f"SELL_SCORE {sell.score:.0f}/100 ({sell.band}).")
            reasons.extend(f.detail for f in sell.factors[:4] if f.detail)
            return "REALIZAÇÃO FORTE", reasons
        if sell.score >= 60 and scaled_sell > 0:
            reasons.append(f"SELL_SCORE {sell.score:.0f}/100 ({sell.band}).")
            reasons.extend(f.detail for f in sell.factors[:4] if f.detail)
            return "REALIZAÇÃO PARCIAL", reasons
        if buy.score >= 60:
            reasons.append(f"BUY_SCORE {buy.score:.0f}/100 ({buy.band}).")
            reasons.extend(f.detail for f in buy.factors[:4] if f.detail)
            if position.has_position and dd is not None and dd <= -0.10:
                return "RECOMPRA TÁTICA", reasons
            return "COMPRA TÁTICA", reasons
        if buy.score >= 40 or sell.score >= 40:
            reasons.append("Scores em zona de observação, sem gatilho tático pleno.")
            return "MONITORAR", reasons
        reasons.append("Sem combinação suficiente de extensão, ciclo e momentum.")
        return "MANTER", reasons


def _fundamentals_note(sell: ScoreResult, buy: ScoreResult, fundamentals: FundamentalsContext | None) -> str | None:
    if fundamentals is None:
        return None
    growth = fundamentals.earnings_growth
    if sell.score >= 60 and growth is not None and growth > 0.10:
        return (
            "SELL_SCORE elevado, porém o crescimento de lucro também é elevado. "
            "Leitura preferencial: possível realização tática, não mudança negativa da tese."
        )
    if buy.score >= 60 and fundamentals.pe is not None and growth is not None and growth < 0:
        return "BUY_SCORE elevado com lucro em contração: tratar como tático, não como confirmação da tese."
    notes = [n for n in fundamentals.notes if n]
    return notes[0] if notes else None
