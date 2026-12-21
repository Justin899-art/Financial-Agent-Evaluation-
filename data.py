# data.py

from decimal import Decimal
from typing import Any, TypedDict

from calculations.common import require_amount


class FinancialRecord(TypedDict):
    """Normalized financial record."""

    company: str
    revenue: Decimal
    operating_income: Decimal


def parse_financial_amount(
    value: Any,
    field_name: str,
) -> Decimal:
    """
    Convert a supported input into a finite Decimal.

    Delegates to the single shared parser used by the calculations
    package, so validation rules cannot drift apart.

    Raises:
        ValueError: If the input cannot represent a finite amount.
    """

    return require_amount(value, field_name)


def validate_financial_data(
    data: dict[str, Any],
) -> FinancialRecord:
    """
    Validate and normalize a basic financial data record.

    Required fields:
        company
        revenue
        operating_income

    Returns:
        A normalized record with Decimal monetary values.

    Raises:
        TypeError: If the input is not a dictionary.
        ValueError: If a required field is invalid.
    """

    if not isinstance(data, dict):
        raise TypeError(
            "Financial data must be provided as a dictionary."
        )

    required_fields = (
        "company",
        "revenue",
        "operating_income",
    )

    for field in required_fields:
        if field not in data:
            raise ValueError(
                f"Missing required field: {field}"
            )

    company = data["company"]

    if not isinstance(company, str):
        raise ValueError(
            "Company must be a string."
        )

    company = company.strip()

    if not company:
        raise ValueError(
            "Company cannot be empty."
        )

    return {
        "company": company,
        "revenue": parse_financial_amount(
            data["revenue"],
            "revenue",
        ),
        "operating_income": parse_financial_amount(
            data["operating_income"],
            "operating_income",
        ),
    }
