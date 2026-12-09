"""Duplicate and price-change detection."""


def normalize_service_name(service_name: str) -> str:
    normalized = service_name.strip().casefold()
    aliases = {"netflix": "넷플릭스"}
    return aliases.get(normalized, normalized)


def is_duplicate(
    existing: list[dict],
    service_name: str,
    payment_date: object,
    amount: int,
) -> bool:
    normalized_name = normalize_service_name(service_name)
    return any(
        normalize_service_name(item["service_name"]) == normalized_name
        and item["payment_date"] == payment_date
        and item["amount"] == amount
        for item in existing
    )


def detect_price_change(previous: dict, current: dict) -> dict:
    same_service = normalize_service_name(previous["service_name"]) == normalize_service_name(current["service_name"])
    changed = same_service and previous["amount"] != current["amount"]
    return {
        "is_price_changed": changed,
        "previous_amount": previous["amount"],
        "current_amount": current["amount"],
    }

