"""Fixed-cost calculations."""

from datetime import date


def monthly_amount(amount: int, cycle: str) -> int:
    if cycle == "monthly":
        return amount
    if cycle == "annual":
        return amount // 12
    raise ValueError("unsupported payment cycle")


def current_month_total(expenses: list[dict], today: date) -> int:
    total = 0
    for expense in expenses:
        if expense["cycle"] == "monthly":
            total += expense["amount"]
        elif expense["cycle"] == "annual" and expense["payment_date"].month == today.month:
            total += expense["amount"]
    return total
