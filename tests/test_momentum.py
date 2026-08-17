from app.config import get_settings
from app.services.momentum_service import (
    REGIME_C,
    REGIME_E,
    REGIME_G,
    MomentumService,
)
from app.services.technical_indicators_service import TechnicalIndicatorsService
from tests.factories import PETR4_PRICE, make_bars


def _eval(pattern: str):
    bars = make_bars(180, start=PETR4_PRICE, pattern=pattern)
    tech = TechnicalIndicatorsService(get_settings()).compute(bars)
    return MomentumService(get_settings()).evaluate(tech), tech


def test_acceleration_detects_short_burst():
    momentum, tech = _eval("accel")
    assert momentum.acceleration.significant is True
    assert momentum.acceleration.excess_vs_medium is not None
    assert momentum.acceleration.excess_vs_medium > 0
    assert momentum.regime in {REGIME_C, "rapid"}


def test_crash_is_not_classified_as_healthy_uptrend():
    momentum, _ = _eval("crash")
    assert momentum.regime in {REGIME_E, "gradual_decline"}
    assert momentum.momentum_label in {"Negativo", "Fraco"}


def test_recovery_regime():
    momentum, _ = _eval("recovery")
    assert momentum.regime in {REGIME_G, "gradual_decline", "neutral"}
