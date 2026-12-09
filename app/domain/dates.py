"""Payment date calculations."""

import calendar
from datetime import date
from zoneinfo import ZoneInfo


def next_payment_date(
    payment_day: int,
    today: date,
    timezone: ZoneInfo,
) -> date:
    """Return the next payment date, clamping oversized days to month-end."""
    del timezone

    current_last_day = calendar.monthrange(today.year, today.month)[1]
    current_payment_day = min(payment_day, current_last_day)

    if today.day <= current_payment_day:
        return date(today.year, today.month, current_payment_day)

    next_year = today.year + (today.month == 12)
    next_month = 1 if today.month == 12 else today.month + 1
    next_last_day = calendar.monthrange(next_year, next_month)[1]
    return date(next_year, next_month, min(payment_day, next_last_day))

