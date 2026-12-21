"""Shared amount parsing and comparison helpers for deterministic calculations."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

DEFAULT_TOLERANCE = Decimal("0.01")


def require_amount(value: Any, field_name: str) -> Decimal:
    """
    Convert ``value`` into a finite ``Decimal``.

    Missing values are never treated as zero.

    Raises:
        ValueError: If the value is missing, boolean, unparseable or non-finite.
    """
    if value is None:
        raise ValueError(f"{field_name} cannot be missing.")
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a valid financial amount.")
    if isinstance(value, Decimal):
        amount = value
    else:
        try:
            amount = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(
                f"{field_name} must be a valid financial amount."
            ) from exc
    if not amount.is_finite():
        raise ValueError(f"{field_name} must be finite.")
    return amount


def require_tolerance(tolerance: Any) -> Decimal:
    """Validate a comparison tolerance: a finite, non-negative Decimal."""
    if not isinstance(tolerance, Decimal) or not tolerance.is_finite():
        raise TypeError("tolerance must be a finite Decimal.")
    if tolerance < 0:
        raise ValueError("tolerance must not be negative.")
    return tolerance


def amounts_equal(
    expected: Decimal,
    reported: Decimal,
    tolerance: Decimal = DEFAULT_TOLERANCE,
) -> bool:
    """Return True when ``|expected - reported| <= tolerance``."""
    return abs(expected - reported) <= require_tolerance(tolerance)
