from __future__ import annotations

from datetime import date, timedelta

from app.models.schemas import Bar

# Synthetic PETR4 fixtures for tests — not live market data.
PETR4 = "PETR4"
PETR4_PRICE = 32.40
PETR4_PM = 18.50
PETR4_EXTENDED = 36.25  # ≈ +95.95% vs PM
PETR4_MM120 = 26.10  # price 32.40 → +24.14% vs MM120
PETR4_PE = 5.82
PETR4_ROE = 28.40
PETR4_DY = 14.50
PETR4_EARNINGS_GROWTH = 15.0


def make_bars(n: int = 300, start: float = PETR4_PRICE, pattern: str = "rise") -> list[Bar]:
    session = date(2023, 1, 2)
    price = start
    bars: list[Bar] = []
    for i in range(n):
        while session.weekday() >= 5:
            session += timedelta(days=1)
        if pattern == "flat":
            price = start
        elif pattern == "rise":
            price *= 1.002
        elif pattern == "crash":
            price *= 0.995
        elif pattern == "accel":
            price *= 1.001 if i < n - 22 else 1.025
        elif pattern == "recovery":
            price *= 0.985 if i < n - 20 else 1.008
        bars.append(
            Bar(
                date=session.isoformat(),
                open=price,
                high=price * 1.01,
                low=price * 0.99,
                close=price,
                volume=45_000_000,
            )
        )
        session += timedelta(days=1)
    return bars
