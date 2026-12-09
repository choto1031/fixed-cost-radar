import pytest

from app.domain.validation import validate_amount


@pytest.mark.parametrize("amount", [1, 1000, 999999])
def test_amount_accepts_positive_integers(amount: int) -> None:
    assert validate_amount(amount) == amount


@pytest.mark.parametrize("amount", [0, -1, -100])
def test_amount_rejects_zero_and_negative_values(amount: int) -> None:
    with pytest.raises(ValueError):
        validate_amount(amount)


@pytest.mark.parametrize("amount", [1.5, 0.1, "1000", "free"])
def test_amount_rejects_fractional_and_text_values(amount: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        validate_amount(amount)

