"""Valuation formulas."""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

__all__ = ["calculate_npv"]


def calculate_npv(
    cash_flows: Iterable[Decimal],
    discount_rate: Decimal,
) -> Decimal:
    """
    Net present value of ``cash_flows`` discounted at ``discount_rate``.

    ``cash_flows[0]`` occurs at t=0 and is not discounted.

    Raises:
        TypeError: If the rate or any cash flow is not a finite Decimal.
        ValueError: If ``cash_flows`` is empty or the rate is <= -100%.
    """
    # Materialize once so generators are not consumed by validation.
    flows = list(cash_flows)

    if not flows:
        raise ValueError("cash_flows must not be empty")

    if not isinstance(discount_rate, Decimal) or not discount_rate.is_finite():
        raise TypeError("discount_rate must be a finite Decimal")

    if any(
        not isinstance(cash_flow, Decimal) or not cash_flow.is_finite()
        for cash_flow in flows
    ):
        raise TypeError("all cash_flows must be finite Decimal values")

    if discount_rate <= Decimal("-1"):
        raise ValueError(
            "discount_rate must be greater than -1 (greater than -100%)"
        )

    factor = Decimal("1") + discount_rate
    return sum(
        (cash_flow / factor**period for period, cash_flow in enumerate(flows)),
        Decimal("0"),
    )
