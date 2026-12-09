from datetime import date
from zoneinfo import ZoneInfo

from app.domain.dates import next_payment_date


SEOUL = ZoneInfo("Asia/Seoul")


def test_payment_on_the_last_day_when_payment_day_exceeds_days_in_month() -> None:
    assert next_payment_date(payment_day=31, today=date(2025, 4, 1), timezone=SEOUL) == date(2025, 4, 30)


def test_payment_on_february_last_day_in_a_non_leap_year() -> None:
    assert next_payment_date(payment_day=31, today=date(2025, 2, 1), timezone=SEOUL) == date(2025, 2, 28)


def test_payment_on_february_29_in_a_leap_year() -> None:
    assert next_payment_date(payment_day=31, today=date(2024, 2, 1), timezone=SEOUL) == date(2024, 2, 29)


def test_today_is_payment_day_and_returns_d_zero_date() -> None:
    assert next_payment_date(payment_day=15, today=date(2025, 5, 15), timezone=SEOUL) == date(2025, 5, 15)


def test_next_payment_moves_to_the_next_month_when_payment_day_has_passed() -> None:
    assert next_payment_date(payment_day=15, today=date(2025, 5, 16), timezone=SEOUL) == date(2025, 6, 16)


def test_passed_payment_day_in_a_31_day_month_is_clamped_in_the_next_month() -> None:
    assert next_payment_date(payment_day=31, today=date(2025, 5, 1), timezone=SEOUL) == date(2025, 5, 31)


def test_clamped_month_end_payment_day_today_returns_d_zero_date() -> None:
    assert next_payment_date(payment_day=31, today=date(2025, 4, 30), timezone=SEOUL) == date(2025, 4, 30)

