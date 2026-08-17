"""BUY_SCORE and SELL_SCORE with configurable weights and named factors."""

from __future__ import annotations

from app.config import Settings
from app.domain import format_pct
from app.models.schemas import (
    CycleSnapshot,
    MomentumSnapshot,
    PositionSnapshot,
    ScoreFactor,
    ScoreResult,
    TechnicalSnapshot,
)


class TacticalScoreService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def sell_score(
        self,
        technical: TechnicalSnapshot,
        momentum: MomentumSnapshot,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
    ) -> ScoreResult:
        components = {
            "short": _sell_short(technical, momentum),
            "medium": _sell_medium(technical),
            "long": _sell_long(technical),
            "extension": _sell_extension(technical),
            "high": _sell_high(technical, momentum),
            "avg_price": _sell_avg(position, momentum) if position.has_position else None,
        }
        return self._assemble("sell", components, technical, momentum, position, cycle)

    def buy_score(
        self,
        technical: TechnicalSnapshot,
        momentum: MomentumSnapshot,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
    ) -> ScoreResult:
        components = {
            "short": _buy_short(technical, momentum),
            "medium": _buy_medium(technical),
            "long": _buy_long(technical),
            "extension": _buy_extension(technical),
            "high": _buy_high(technical, cycle),
            "avg_price": _buy_avg(position, cycle) if position.has_position else None,
        }
        return self._assemble("buy", components, technical, momentum, position, cycle)

    def _assemble(
        self,
        kind: str,
        components: dict[str, float | None],
        technical: TechnicalSnapshot,
        momentum: MomentumSnapshot,
        position: PositionSnapshot,
        cycle: CycleSnapshot,
    ) -> ScoreResult:
        weights = dict(self.settings.score_weights)
        available = {k: v for k, v in components.items() if v is not None}
        used_weights = {k: weights[k] for k in available if k in weights}
        total_w = sum(used_weights.values()) or 1.0
        score = sum(available[k] * used_weights[k] for k in used_weights) / total_w * 100.0
        score = round(max(0.0, min(100.0, score)), 1)

        factors = [
            ScoreFactor(
                key=key,
                label=_factor_label(key),
                value=available.get(key),
                contribution=round(available[key] * used_weights[key] / total_w * 100.0, 1),
                detail=_factor_detail(key, kind, technical, momentum, position, cycle),
            )
            for key in used_weights
        ]
        factors.sort(key=lambda f: f.contribution, reverse=True)
        missing = [k for k, v in components.items() if v is None]
        band = self._band(kind, score)
        interpretation = _interpretation(kind, score, band, momentum, position, cycle, technical)
        return ScoreResult(
            score=score,
            band=band,
            factors=factors,
            interpretation=interpretation,
            missing=missing,
        )

    def _band(self, kind: str, score: float) -> str:
        s = self.settings
        if kind == "sell":
            if score <= s.sell_band_none:
                return "sem sinal de venda"
            if score <= s.sell_band_watch:
                return "atenção"
            if score <= s.sell_band_moderate:
                return "realização tática moderada"
            if score <= s.sell_band_strong:
                return "realização tática forte"
            return "realização tática muito forte"
        if score <= s.buy_band_none:
            return "sem sinal de compra"
        if score <= s.buy_band_watch:
            return "observar"
        if score <= s.buy_band_moderate:
            return "possível compra/recompra"
        if score <= s.buy_band_strong:
            return "compra/recompra tática forte"
        return "oportunidade tática excepcional"


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _lin(value: float | None, low: float, high: float) -> float | None:
    if value is None:
        return None
    if high == low:
        return None
    return _clip01((value - low) / (high - low))


def _sell_short(technical: TechnicalSnapshot, momentum: MomentumSnapshot) -> float:
    r20 = _lin(technical.returns.get("20d"), 0.05, 0.30) or 0.0
    acc = 0.0
    if momentum.acceleration.significant and (momentum.acceleration.excess_vs_medium or 0) > 0:
        acc = _lin(momentum.acceleration.excess_vs_medium, 0.05, 0.25) or 0.7
    streak = _clip01(technical.up_streak / 8.0)
    return _clip01(0.5 * r20 + 0.3 * acc + 0.2 * streak)


def _sell_medium(technical: TechnicalSnapshot) -> float:
    r60 = _lin(technical.returns.get("60d"), 0.08, 0.50) or 0.0
    r120 = _lin(technical.returns.get("120d"), 0.10, 0.80) or 0.0
    mm50 = technical.moving_averages.get("mm50")
    mm120 = technical.moving_averages.get("mm120")
    slope = 0.0
    for ma in (mm50, mm120):
        if ma and ma.slope_pct is not None:
            slope = max(slope, _lin(ma.slope_pct, 0.0, 0.06) or 0.0)
    return _clip01(0.4 * r60 + 0.4 * r120 + 0.2 * slope)


def _sell_long(technical: TechnicalSnapshot) -> float:
    r252 = _lin(technical.returns.get("252d"), 0.10, 1.00) or 0.0
    mm200 = technical.moving_averages.get("mm200")
    above = 1.0 if mm200 and mm200.price_above else 0.3 if mm200 else 0.5
    dist = _lin(mm200.distance_pct if mm200 else None, 0.0, 0.30) or 0.0
    return _clip01(0.5 * r252 + 0.2 * above + 0.3 * dist)


def _sell_extension(technical: TechnicalSnapshot) -> float:
    distances = []
    for key in ("mm50", "mm120", "mm200"):
        ma = technical.moving_averages.get(key)
        if ma and ma.distance_pct is not None:
            distances.append(ma.distance_pct)
    if not distances:
        return 0.0
    peak = max(distances)
    return _lin(peak, 0.08, 0.35) or 0.0


def _sell_high(technical: TechnicalSnapshot, momentum: MomentumSnapshot) -> float:
    dd = technical.drawdowns.get("252d")
    if dd is None:
        dd = technical.drawdowns.get("60d")
    proximity = _lin(dd, -0.12, 0.0) if dd is not None else 0.0
    rally = _lin(technical.returns.get("60d"), 0.10, 0.40) or 0.0
    boost = 0.2 if momentum.acceleration.significant else 0.0
    return _clip01(0.6 * (proximity or 0.0) + 0.3 * rally + boost)


def _sell_avg(position: PositionSnapshot, momentum: MomentumSnapshot) -> float:
    if position.distance_from_avg is None:
        return 0.0
    base = _lin(position.distance_from_avg, 0.30, 1.20) or 0.0
    if momentum.acceleration.significant:
        base = _clip01(base * 1.15 + 0.1)
    r252 = None
    # slow multi-year gains should not score like a few-month spike; dampen if acceleration is not significant
    if not momentum.acceleration.significant:
        base *= 0.75
    return _clip01(base)


def _buy_short(technical: TechnicalSnapshot, momentum: MomentumSnapshot) -> float:
    r20 = technical.returns.get("20d")
    r5 = technical.returns.get("5d")
    if r20 is not None and r20 < 0:
        drop = _lin(r20, -0.25, -0.03) or 0.0
    else:
        drop = 0.0
    recovering = 0.0
    if r20 is not None and r20 < 0 and r5 is not None and r5 > 0:
        recovering = _lin(r5, 0.0, 0.08) or 0.4
    decelerating = 0.0
    if momentum.acceleration.excess_vs_medium is not None and momentum.acceleration.excess_vs_medium > 0 and (r20 or 0) < 0:
        decelerating = 0.5
    if momentum.regime == "recovery_after_drop":
        recovering = max(recovering, 0.7)
    # A raw crash without deceleration/recovery stays muted.
    crash_only = drop if recovering == 0 and decelerating == 0 else 0.0
    return _clip01(0.35 * drop + 0.4 * recovering + 0.25 * decelerating + 0.15 * crash_only * 0.3)


def _buy_medium(technical: TechnicalSnapshot) -> float:
    r60 = technical.returns.get("60d")
    r120 = technical.returns.get("120d")
    below = 0.0
    mm50 = technical.moving_averages.get("mm50")
    mm120 = technical.moving_averages.get("mm120")
    if mm120 and mm120.distance_pct is not None and mm120.distance_pct < 0:
        below = _lin(mm120.distance_pct, -0.20, -0.03) or 0.0
    elif mm50 and mm50.distance_pct is not None and mm50.distance_pct < 0:
        below = _lin(mm50.distance_pct, -0.15, -0.02) or 0.0
    neg = 0.0
    if r60 is not None and r60 < 0:
        neg = _lin(r60, -0.30, -0.05) or 0.0
    return _clip01(0.5 * below + 0.5 * neg)


def _buy_long(technical: TechnicalSnapshot) -> float:
    r252 = technical.returns.get("252d")
    mm200 = technical.moving_averages.get("mm200")
    dd = technical.drawdowns.get("252d") or technical.drawdowns.get("all")
    draw = _lin(dd, -0.40, -0.08) if dd is not None and dd < 0 else 0.0
    below = 1.0 if mm200 and mm200.price_above is False else 0.2
    return _clip01(0.6 * (draw or 0.0) + 0.4 * below)


def _buy_extension(technical: TechnicalSnapshot) -> float:
    mm120 = technical.moving_averages.get("mm120")
    dist = mm120.distance_pct if mm120 else None
    if dist is None:
        return 0.0
    if dist >= 0:
        return 0.0
    return _lin(dist, -0.25, -0.04) or 0.0


def _buy_high(technical: TechnicalSnapshot, cycle: CycleSnapshot) -> float:
    dd = cycle.drawdown_from_high if cycle.drawdown_from_high is not None else technical.drawdowns.get("60d")
    if dd is None or dd >= 0:
        return 0.0
    return _lin(dd, -0.30, -0.08) or 0.0


def _buy_avg(position: PositionSnapshot, cycle: CycleSnapshot) -> float:
    dd = cycle.drawdown_from_high or 0.0
    if dd <= -0.10:
        return _lin(dd, -0.30, -0.10) or 0.4
    if position.distance_from_avg is not None and position.distance_from_avg < 0:
        return _lin(position.distance_from_avg, -0.25, -0.05) or 0.3
    return 0.1


def _factor_label(key: str) -> str:
    return {
        "short": "Momentum curto prazo",
        "medium": "Momentum médio prazo",
        "long": "Momentum longo prazo",
        "extension": "Extensão vs médias",
        "high": "Distância da máxima recente",
        "avg_price": "Distância do preço médio",
    }.get(key, key)


def _factor_detail(
    key: str,
    kind: str,
    technical: TechnicalSnapshot,
    momentum: MomentumSnapshot,
    position: PositionSnapshot,
    cycle: CycleSnapshot,
) -> str:
    if key == "short":
        return f"retorno 20 pregões {format_pct(technical.returns.get('20d'))}; aceleração {'sim' if momentum.acceleration.significant else 'não'}"
    if key == "medium":
        return f"retorno 60d {format_pct(technical.returns.get('60d'))}; 120d {format_pct(technical.returns.get('120d'))}"
    if key == "long":
        return f"retorno 252d {format_pct(technical.returns.get('252d'))}"
    if key == "extension":
        mm120 = technical.moving_averages.get("mm120")
        dist = mm120.distance_pct if mm120 else None
        return f"distância MM120 {format_pct(dist)}"
    if key == "high":
        dd = cycle.drawdown_from_high if cycle.drawdown_from_high is not None else technical.drawdowns.get("252d")
        return f"drawdown da máxima {format_pct(dd)}"
    if key == "avg_price":
        return f"distância do PM {format_pct(position.distance_from_avg)}"
    return ""


def _interpretation(
    kind: str,
    score: float,
    band: str,
    momentum: MomentumSnapshot,
    position: PositionSnapshot,
    cycle: CycleSnapshot,
    technical: TechnicalSnapshot,
) -> str:
    if kind == "sell":
        parts = [
            f"Interpretação: {momentum.regime_label.lower()}.",
            f"Extensão {momentum.extension_label.lower()}.",
        ]
        if position.has_position and position.distance_from_avg is not None:
            parts.append(f"Posição {format_pct(position.distance_from_avg)} em relação ao preço médio.")
        if momentum.acceleration.significant:
            parts.append("A velocidade recente do movimento está acima do ritmo de médio prazo.")
        parts.append("Score de venda tática, não ordem automática de liquidação.")
        return " ".join(parts)
    parts = [
        f"Interpretação: {momentum.regime_label.lower()}.",
        f"Drawdown da máxima do ciclo {format_pct(cycle.drawdown_from_high)}.",
    ]
    if technical.returns.get("20d") is not None:
        parts.append(f"Retorno de 20 pregões {format_pct(technical.returns.get('20d'))}.")
    parts.append("Queda isolada não é sinal de compra; o score combina desaceleração, médias e ciclo.")
    return " ".join(parts)
