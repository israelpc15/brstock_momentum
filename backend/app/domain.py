"""Shared domain helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ_SP = ZoneInfo("America/Sao_Paulo")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now_sp() -> datetime:
    return datetime.now(TZ_SP)


def ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ_SP)
    return dt


def format_datetime_br(dt: datetime) -> str:
    return ensure_aware(dt).astimezone(TZ_SP).strftime("%d/%m/%Y %H:%M")


def format_pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "n/d"
    sign = "+" if value >= 0 else ""
    return f"{sign}{value * 100:.{digits}f}%"


def format_money(value: float | None) -> str:
    if value is None:
        return "n/d"
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def scale(value: float | None, low: float, high: float, invert: bool = False) -> float | None:
    if value is None or high == low:
        return None
    t = (value - low) / (high - low)
    t = clamp(t)
    return 1.0 - t if invert else t


def business_age_days(last: date, today: date) -> int:
    """Count weekdays strictly after last up to and including today."""
    if today <= last:
        return 0
    days = 0
    cursor = last
    while cursor < today:
        cursor += timedelta(days=1)
        if cursor.weekday() < 5:
            days += 1
    return days


def is_stale(market_ts: datetime, today: date | None, max_age_days: int) -> bool:
    market_date = ensure_aware(market_ts).astimezone(TZ_SP).date()
    today = today or now_sp().date()
    return business_age_days(market_date, today) > max_age_days


def session_date_str(value: datetime | date | str) -> str:
    if isinstance(value, str):
        return value[:10]
    if isinstance(value, datetime):
        return ensure_aware(value).astimezone(TZ_SP).date().isoformat()
    return value.isoformat()


def b3_close_datetime(session: date) -> datetime:
    return datetime(session.year, session.month, session.day, 17, 30, tzinfo=TZ_SP)
