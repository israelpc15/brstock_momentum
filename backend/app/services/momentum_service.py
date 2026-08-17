"""Multi-factor momentum: returns, MAs, streaks, acceleration, volatility, distance from highs."""

from __future__ import annotations

from app.config import Settings
from app.models.schemas import AccelerationSnapshot, MomentumSnapshot, TechnicalSnapshot


REGIME_A = "gradual_healthy"
REGIME_B = "rapid"
REGIME_C = "extremely_accelerated"
REGIME_D = "gradual_decline"
REGIME_E = "accelerated_decline"
REGIME_F = "drop_after_rally"
REGIME_G = "recovery_after_drop"
REGIME_NEUTRAL = "neutral"

REGIME_LABELS = {
    REGIME_A: "Valorização gradual e saudável",
    REGIME_B: "Valorização rápida",
    REGIME_C: "Valorização extremamente acelerada",
    REGIME_D: "Queda gradual",
    REGIME_E: "Queda acelerada",
    REGIME_F: "Queda após forte valorização",
    REGIME_G: "Recuperação após forte queda",
    REGIME_NEUTRAL: "Movimento indefinido",
}


class MomentumService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def evaluate(self, technical: TechnicalSnapshot) -> MomentumSnapshot:
        acceleration = self.acceleration(technical)
        regime = self._classify(technical, acceleration)
        notes = self._notes(technical, acceleration, regime)
        return MomentumSnapshot(
            regime=regime,
            regime_label=REGIME_LABELS[regime],
            momentum_label=_momentum_label(technical, regime),
            trend_label=_trend_label(technical),
            extension_label=_extension_label(technical),
            acceleration=acceleration,
            notes=notes,
        )

    def acceleration(self, technical: TechnicalSnapshot) -> AccelerationSnapshot:
        short_p = self.settings.acceleration_short_period
        medium_p = self.settings.acceleration_medium_period
        long_p = self.settings.acceleration_long_period
        r_short = technical.returns.get(f"{short_p}d")
        r_medium = technical.returns.get(f"{medium_p}d")
        r_long = technical.returns.get(f"{long_p}d")
        implied_m = _implied_short(r_medium, medium_p, short_p)
        implied_l = _implied_short(r_long, long_p, short_p)
        excess_m = (r_short - implied_m) if r_short is not None and implied_m is not None else None
        excess_l = (r_short - implied_l) if r_short is not None and implied_l is not None else None
        ratio_m = _safe_ratio(r_short, implied_m)
        significant = False
        if excess_m is not None and abs(excess_m) >= 0.08 and (ratio_m is None or abs(ratio_m) >= 1.6):
            significant = True
        if excess_l is not None and abs(excess_l) >= 0.12:
            significant = True
        return AccelerationSnapshot(
            return_short=r_short,
            implied_short_from_medium=implied_m,
            implied_short_from_long=implied_l,
            excess_vs_medium=excess_m,
            excess_vs_long=excess_l,
            ratio_vs_medium=ratio_m,
            significant=significant,
        )

    def _classify(self, technical: TechnicalSnapshot, acceleration: AccelerationSnapshot) -> str:
        r20 = technical.returns.get("20d")
        r60 = technical.returns.get("60d")
        r120 = technical.returns.get("120d")
        excess = acceleration.excess_vs_medium
        ratio = acceleration.ratio_vs_medium or 0.0

        if r60 is not None and r60 > 0.20 and r20 is not None and r20 < -0.08:
            return REGIME_F
        if r60 is not None and r60 < -0.15 and r20 is not None and r20 > 0.03:
            return REGIME_G
        if r120 is not None and r120 < -0.20 and r20 is not None and r20 > 0.02:
            return REGIME_G
        if r20 is not None and r20 > 0.18 and acceleration.significant and (ratio >= 2.0 or (excess or 0) > 0.15):
            return REGIME_C
        if r20 is not None and r20 > 0.10 and (ratio >= 1.4 or (excess or 0) > 0.06):
            return REGIME_B
        if r20 is not None and r20 < -0.10 and (ratio <= -1.4 or (excess or 0) < -0.06):
            return REGIME_E
        if r20 is not None and r20 < -0.03 and (r60 is None or r60 <= 0):
            return REGIME_D
        if r20 is not None and r20 > 0.02 and (r60 is None or r60 >= 0) and not acceleration.significant:
            return REGIME_A
        if r120 is not None and r120 > 0.10 and (r20 is None or r20 >= 0):
            return REGIME_A
        return REGIME_NEUTRAL

    def _notes(
        self,
        technical: TechnicalSnapshot,
        acceleration: AccelerationSnapshot,
        regime: str,
    ) -> list[str]:
        notes = [REGIME_LABELS[regime]]
        if acceleration.significant and acceleration.excess_vs_medium is not None:
            notes.append(
                "Aceleração relevante: o retorno de curto prazo diverge do ritmo de médio prazo."
            )
        if technical.up_streak >= 5:
            notes.append(f"Sequência de {technical.up_streak} pregões de alta.")
        if technical.down_streak >= 5:
            notes.append(f"Sequência de {technical.down_streak} pregões de baixa.")
        return notes


def _implied_short(period_return: float | None, period: int, short: int) -> float | None:
    if period_return is None or period <= 0:
        return None
    try:
        return (1.0 + period_return) ** (short / period) - 1.0
    except (OverflowError, ValueError):
        return None


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or abs(denominator) < 1e-6:
        return None
    return numerator / denominator


def _momentum_label(technical: TechnicalSnapshot, regime: str) -> str:
    r20 = technical.returns.get("20d") or 0.0
    r60 = technical.returns.get("60d") or 0.0
    if regime in {REGIME_C, REGIME_B} or (r20 > 0.12 and r60 > 0.15):
        return "Forte"
    if regime in {REGIME_A} or r20 > 0.04:
        return "Moderado"
    if regime in {REGIME_E, REGIME_D, REGIME_F} or r20 < -0.05:
        return "Negativo"
    if r20 < 0:
        return "Fraco"
    return "Neutro"


def _trend_label(technical: TechnicalSnapshot) -> str:
    mm50 = technical.moving_averages.get("mm50")
    mm200 = technical.moving_averages.get("mm200")
    above_50 = mm50.price_above if mm50 else None
    above_200 = mm200.price_above if mm200 else None
    slope50 = mm50.slope_pct if mm50 else None
    if above_50 and (above_200 or above_200 is None) and (slope50 is None or slope50 >= 0):
        return "Alta"
    if above_50 is False and (above_200 is False or (slope50 is not None and slope50 < 0)):
        return "Baixa"
    return "Lateral"


def _extension_label(technical: TechnicalSnapshot) -> str:
    mm120 = technical.moving_averages.get("mm120")
    distance = mm120.distance_pct if mm120 else None
    if distance is None:
        mm50 = technical.moving_averages.get("mm50")
        distance = mm50.distance_pct if mm50 else None
    if distance is None:
        return "Normal"
    if distance >= 0.25 or distance <= -0.25:
        return "Extrema"
    if distance >= 0.12 or distance <= -0.12:
        return "Elevada"
    return "Normal"
