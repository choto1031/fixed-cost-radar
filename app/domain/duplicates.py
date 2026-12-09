"""Duplicate and price-change detection."""


def is_duplicate(
    existing: list[dict],
    service_name: str,
    payment_date: object,
    amount: int,
) -> bool:
    normalized_name = service_name.strip().casefold()
    return any(
        item["service_name"].strip().casefold() == normalized_name
        and item["payment_date"] == payment_date
        and item["amount"] == amount
        for item in existing
    )


def detect_price_change(previous: dict, current: dict) -> dict:
    same_service = previous["service_name"].strip().casefold() == current["service_name"].strip().casefold()
    changed = same_service and previous["amount"] != current["amount"]
    return {
        "is_price_changed": changed,
        "previous_amount": previous["amount"],
        "current_amount": current["amount"],
    }

