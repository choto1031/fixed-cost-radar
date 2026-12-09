"""Duplicate and price-change detection."""


def is_duplicate(
    existing: list[dict],
    service_name: str,
    payment_date: object,
    amount: int,
) -> bool:
    raise NotImplementedError


def detect_price_change(previous: dict, current: dict) -> dict:
    raise NotImplementedError

