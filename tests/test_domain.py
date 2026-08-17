from datetime import date, datetime

from app.domain import TZ_SP, business_age_days, is_stale, scale


def test_business_age_friday_to_monday_is_one():
    assert business_age_days(date(2026, 8, 14), date(2026, 8, 17)) == 1


def test_stale_after_more_than_one_business_day():
    friday_close = datetime(2026, 8, 14, 17, 30, tzinfo=TZ_SP)
    assert is_stale(friday_close, date(2026, 8, 17), 1) is False
    assert is_stale(friday_close, date(2026, 8, 18), 1) is True


def test_scale_clamps():
    assert scale(0.5, 0, 1) == 0.5
    assert scale(2, 0, 1) == 1
    assert scale(-1, 0, 1) == 0
    assert scale(0.2, 0, 1, invert=True) == 0.8
