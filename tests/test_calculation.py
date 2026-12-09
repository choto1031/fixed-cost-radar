from datetime import date

from app.domain.calculation import monthly_amount, current_month_total


def test_annual_payment_monthly_amount_is_floored_after_dividing_by_twelve() -> None:
    assert monthly_amount(amount=10000, cycle="annual") == 833


def test_monthly_payment_monthly_amount_is_unchanged() -> None:
    assert monthly_amount(amount=10000, cycle="monthly") == 10000


def test_current_month_total_includes_all_monthly_payments_and_due_annual_payments() -> None:
    expenses = [
        {"amount": 12000, "cycle": "monthly", "payment_date": date(2025, 5, 3)},
        {"amount": 24000, "cycle": "monthly", "payment_date": date(2025, 5, 20)},
        {"amount": 120000, "cycle": "annual", "payment_date": date(2025, 5, 25)},
        {"amount": 360000, "cycle": "annual", "payment_date": date(2025, 6, 25)},
    ]

    assert current_month_total(expenses, today=date(2025, 5, 1)) == 156000

