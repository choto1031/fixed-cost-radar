from datetime import date

from app.domain.duplicates import is_duplicate, detect_price_change


def test_same_service_date_and_amount_is_duplicate_ignoring_name_spacing_and_case() -> None:
    existing = [{"service_name": "  Netflix ", "payment_date": date(2025, 5, 15), "amount": 17000}]

    assert is_duplicate(existing, "netflix", date(2025, 5, 15), 17000) is True


def test_different_service_date_or_amount_is_not_duplicate() -> None:
    existing = [{"service_name": "Netflix", "payment_date": date(2025, 5, 15), "amount": 17000}]

    assert is_duplicate(existing, "Netflix", date(2025, 5, 15), 18000) is False
    assert is_duplicate(existing, "Netflix", date(2025, 5, 16), 17000) is False
    assert is_duplicate(existing, "Disney+", date(2025, 5, 15), 17000) is False


def test_same_service_with_different_amount_is_marked_as_price_change_and_old_amount_is_preserved() -> None:
    previous = {"service_name": "  Netflix ", "payment_date": date(2025, 5, 15), "amount": 17000}
    current = {"service_name": "NETFLIX", "payment_date": date(2025, 5, 15), "amount": 18000}

    assert detect_price_change(previous, current) == {
        "is_price_changed": True,
        "previous_amount": 17000,
        "current_amount": 18000,
    }

