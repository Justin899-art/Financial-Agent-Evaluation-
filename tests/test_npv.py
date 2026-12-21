"""Tests for calculate_npv."""
from __future__ import annotations

from decimal import Decimal

import pytest

from calculations.valuation import calculate_npv

# Decimal division rounds to 28 significant digits, so compare within a
# tolerance instead of relying on both sides rounding identically.
TOLERANCE = Decimal("1e-20")


def assert_close(actual: Decimal, expected: Decimal) -> None:
    assert abs(actual - expected) <= TOLERANCE, f"{actual} != {expected}"


@pytest.mark.parametrize(
    "cash_flows, discount_rate, expected",
    [
        pytest.param(
            [Decimal("-100"), Decimal("60"), Decimal("60")],
            Decimal("0.10"),
            Decimal("-100")
            + Decimal("60") / Decimal("1.10")
            + Decimal("60") / Decimal("1.10") ** 2,
            id="standard_positive_discount_rate",
        ),
        pytest.param(
            [Decimal("-1_000"), Decimal("400"), Decimal("400"), Decimal("400")],
            Decimal("0.08"),
            Decimal("-1_000")
            + Decimal("400") / Decimal("1.08")
            + Decimal("400") / Decimal("1.08") ** 2
            + Decimal("400") / Decimal("1.08") ** 3,
            id="multi_period_project",
        ),
        pytest.param(
            [Decimal("100"), Decimal("50")],
            Decimal("0.10"),
            Decimal("100") + Decimal("50") / Decimal("1.10"),
            id="positive_cash_flows",
        ),
    ],
)
def test_calculate_npv_happy_path(cash_flows, discount_rate, expected):
    assert_close(calculate_npv(cash_flows, discount_rate), expected)


@pytest.mark.parametrize(
    "cash_flows, discount_rate, expected",
    [
        pytest.param(
            [Decimal("100")],
            Decimal("0.10"),
            Decimal("100"),
            id="only_period_zero_cash_flow_is_undiscounted",
        ),
        pytest.param(
            [Decimal("100"), Decimal("0")],
            Decimal("0.10"),
            Decimal("100"),
            id="zero_future_cash_flow",
        ),
        pytest.param(
            [Decimal("100"), Decimal("100")],
            Decimal("0"),
            Decimal("200"),
            id="zero_discount_rate",
        ),
        pytest.param(
            [Decimal("100"), Decimal("100")],
            Decimal("-0.50"),
            Decimal("300"),
            id="negative_discount_rate_above_minus_100_percent",
        ),
        pytest.param(
            [Decimal("0"), Decimal("100")],
            Decimal("0.10"),
            Decimal("100") / Decimal("1.10"),
            id="zero_initial_cash_flow",
        ),
    ],
)
def test_calculate_npv_boundary_cases(cash_flows, discount_rate, expected):
    assert_close(calculate_npv(cash_flows, discount_rate), expected)


def test_npv_decreases_when_discount_rate_increases():
    cash_flows = [Decimal("-100"), Decimal("70"), Decimal("70")]

    npv_at_5_percent = calculate_npv(cash_flows, Decimal("0.05"))
    npv_at_10_percent = calculate_npv(cash_flows, Decimal("0.10"))

    assert npv_at_5_percent > npv_at_10_percent


def test_generator_input_is_not_consumed_by_validation():
    # Regression: validation used to exhaust generators, returning 0.
    flows = (Decimal(x) for x in ("-100", "60", "60"))
    expected = calculate_npv(
        [Decimal("-100"), Decimal("60"), Decimal("60")], Decimal("0.10")
    )
    assert calculate_npv(flows, Decimal("0.10")) == expected
    assert expected != 0


@pytest.mark.parametrize(
    "cash_flows, discount_rate, expected_message",
    [
        pytest.param(
            [], Decimal("0.10"), "cash_flows must not be empty",
            id="empty_cash_flows",
        ),
        pytest.param(
            [Decimal("100")], Decimal("-1"),
            "discount_rate must be greater than -1",
            id="discount_rate_equal_to_minus_100_percent",
        ),
        pytest.param(
            [Decimal("100")], Decimal("-1.01"),
            "discount_rate must be greater than -1",
            id="discount_rate_below_minus_100_percent",
        ),
    ],
)
def test_calculate_npv_rejects_invalid_inputs(
    cash_flows, discount_rate, expected_message
):
    with pytest.raises(ValueError, match=expected_message):
        calculate_npv(cash_flows, discount_rate)


@pytest.mark.parametrize(
    "cash_flows, discount_rate",
    [
        pytest.param([100, 60], Decimal("0.10"), id="integer_cash_flows"),
        pytest.param(
            [Decimal("100"), Decimal("60")], 0.10, id="float_discount_rate"
        ),
        pytest.param(["100", "60"], Decimal("0.10"), id="string_cash_flows"),
        pytest.param(
            [Decimal("-100"), Decimal("60")], Decimal("NaN"),
            id="nan_discount_rate",
        ),
        pytest.param(
            [Decimal("-100"), Decimal("60")], Decimal("Infinity"),
            id="infinite_discount_rate",
        ),
        pytest.param(
            [Decimal("NaN"), Decimal("60")], Decimal("0.10"),
            id="nan_cash_flow",
        ),
    ],
)
def test_calculate_npv_rejects_wrong_types(cash_flows, discount_rate):
    with pytest.raises(TypeError):
        calculate_npv(cash_flows, discount_rate)
