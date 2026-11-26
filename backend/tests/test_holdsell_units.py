"""F17 farmer cost entry: every standard unit converts to rupees per quintal per month."""

import pytest

from maaru.holdsell import units as U


def test_prices_and_quantities_convert_through_quintals():
    assert U.price_per_quintal(25, "kg") == pytest.approx(2500)
    assert U.price_per_quintal(25000, "tonne") == pytest.approx(2500)
    assert U.price_per_quintal(1875, "bag", bag_kg=75) == pytest.approx(2500)
    assert U.to_quintals(2, "tonne") == pytest.approx(20)
    assert U.to_quintals(40, "bag", bag_kg=50) == pytest.approx(20)
    with pytest.raises(ValueError, match="bag weight"):
        U.price_per_quintal(100, "bag")


def test_rent_periods_and_loss_and_interest():
    assert U.rent_per_quintal_month(120, "quintal", "year") == pytest.approx(10)
    assert U.rent_per_quintal_month(5, "bag", "month", bag_kg=50) == pytest.approx(10)
    assert U.rent_per_quintal_month(60, "quintal", "one_time", months=6) == pytest.approx(10)
    m = U.loss_per_month(6, "total", months=6)
    assert (1 - m) ** 6 == pytest.approx(0.94)  # compounding back gives the stated total
    assert U.interest_per_month(12, "per_year") == pytest.approx(0.01)
