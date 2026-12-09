"""Input validation rules."""


def validate_amount(amount: object) -> int:
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError("amount must be an integer")
    if amount < 1:
        raise ValueError("amount must be at least 1")
    return amount

