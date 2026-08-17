"""Technical indicators computed from raw OHLCV. Never reuse third-party moving averages."""

from __future__ import annotations

import math

from app.config import Settings
from app.models.schemas import Bar, MovingAverageSnapshot, TechnicalSnapshot


class TechnicalIndicatorsService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def compute(self, bars: list[Bar], price: float | None = None) -> TechnicalSnapshot:
        closes = [b.close for b in bars]
        last_price = price if price is not None else (closes[-1] if closes else 0.0)
        insufficient: list[str] = []
        returns = {}
        for period in self.settings.return_periods:
            key = f"{period}d"
            returns[key] = _period_return(closes, period)
            if returns[key] is None:
                insufficient.append(f"return_{key}")
        returns["inception"] = _period_return(closes, len(closes) - 1) if len(closes) > 1 else None

        highs: dict[str, float | None] = {"all": max(closes) if closes else None}
        lows: dict[str, float | None] = {"all": min(closes) if closes else None}
        drawdowns: dict[str, float | None] = {}
        distance_from_lows: dict[str, float | None] = {}
        for period in self.settings.high_low_periods:
            window = closes[-period:] if len(closes) >= period else None
            if window is None:
                highs[f"{period}d"] = None
                lows[f"{period}d"] = None
                insufficient.append(f"high_{period}d")
            else:
                highs[f"{period}d"] = max(window)
                lows[f"{period}d"] = min(window)
            high = highs.get(f"{period}d")
            low = lows.get(f"{period}d")
            drawdowns[f"{period}d"] = (last_price / high - 1.0) if high else None
            distance_from_lows[f"{period}d"] = (last_price / low - 1.0) if low else None
        if highs["all"]:
            drawdowns["all"] = last_price / highs["all"] - 1.0
        if lows["all"]:
            distance_from_lows["all"] = last_price / lows["all"] - 1.0

        moving_averages: dict[str, MovingAverageSnapshot] = {}
        ma_series: dict[int, list[float | None]] = {}
        for period in self.settings.ma_periods:
            series = _sma(closes, period)
            ma_series[period] = series
            last_ma = _last_valid(series)
            missing = last_ma is None
            if missing:
                insufficient.append(f"mm{period}")
            slope = _slope_pct(series, self.settings.ma_slope_lookback)
            moving_averages[f"mm{period}"] = MovingAverageSnapshot(
                period=period,
                value=last_ma,
                distance_pct=(last_price / last_ma - 1.0) if last_ma else None,
                slope_pct=slope,
                price_above=(last_price > last_ma) if last_ma else None,
                insufficient_data=missing,
            )

        crosses = _detect_crosses(closes, ma_series)
        vol = _volatility(closes, self.settings.volatility_period)
        if vol is None:
            insufficient.append("volatility")
        up_streak, down_streak = _streaks(closes, self.settings.streak_lookback)

        return TechnicalSnapshot(
            price=last_price,
            returns=returns,
            highs=highs,
            lows=lows,
            drawdowns=drawdowns,
            distance_from_lows=distance_from_lows,
            moving_averages=moving_averages,
            crosses=crosses,
            volatility=vol,
            up_streak=up_streak,
            down_streak=down_streak,
            insufficient=insufficient,
        )


def _period_return(closes: list[float], period: int) -> float | None:
    if period <= 0 or len(closes) <= period:
        return None
    start = closes[-period - 1]
    end = closes[-1]
    if start == 0:
        return None
    return end / start - 1.0


def _sma(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if window <= 0:
        return out
    running = 0.0
    for i, value in enumerate(values):
        running += value
        if i >= window:
            running -= values[i - window]
        if i >= window - 1:
            out[i] = running / window
    return out


def _last_valid(series: list[float | None]) -> float | None:
    for value in reversed(series):
        if value is not None:
            return value
    return None


def _slope_pct(series: list[float | None], lookback: int) -> float | None:
    last = _last_valid(series)
    if last is None or lookback <= 0 or len(series) <= lookback:
        return None
    previous = series[-1 - lookback]
    if previous is None or previous == 0:
        return None
    return last / previous - 1.0


def _detect_crosses(closes: list[float], ma_series: dict[int, list[float | None]]) -> list[str]:
    crosses: list[str] = []
    if len(closes) < 2:
        return crosses
    for period, series in ma_series.items():
        prev_ma, last_ma = series[-2], series[-1]
        if prev_ma is None or last_ma is None:
            continue
        prev_price, last_price = closes[-2], closes[-1]
        if prev_price <= prev_ma and last_price > last_ma:
            crosses.append(f"price_crossed_above_mm{period}")
        elif prev_price >= prev_ma and last_price < last_ma:
            crosses.append(f"price_crossed_below_mm{period}")
    if 20 in ma_series and 50 in ma_series:
        fast, slow = ma_series[20], ma_series[50]
        if all(x is not None for x in (fast[-1], fast[-2], slow[-1], slow[-2])):
            if fast[-2] <= slow[-2] and fast[-1] > slow[-1]:
                crosses.append("mm20_crossed_above_mm50")
            elif fast[-2] >= slow[-2] and fast[-1] < slow[-1]:
                crosses.append("mm20_crossed_below_mm50")
    return crosses


def _volatility(closes: list[float], period: int) -> float | None:
    if len(closes) <= period:
        return None
    rets = []
    window = closes[-(period + 1) :]
    for i in range(1, len(window)):
        if window[i - 1] == 0:
            continue
        rets.append(math.log(window[i] / window[i - 1]))
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252)


def _streaks(closes: list[float], lookback: int) -> tuple[int, int]:
    if len(closes) < 2:
        return 0, 0
    window = closes[-lookback:] if len(closes) >= lookback else closes
    up = down = 0
    for i in range(len(window) - 1, 0, -1):
        if window[i] > window[i - 1]:
            if down:
                break
            up += 1
        elif window[i] < window[i - 1]:
            if up:
                break
            down += 1
        else:
            break
    return up, down
