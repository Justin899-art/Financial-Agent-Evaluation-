"""Task and agent-response models shared by the dataset, agents and evaluators."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Category = Literal["income_statement", "balance_sheet", "valuation"]

Metric = Literal[
    # income_statement
    "gross_profit",
    "ebitda",
    "ebit",
    "ebt",
    "net_income",
    # balance_sheet
    "total_current_assets",
    "total_assets",
    "total_liabilities",
    "total_equity",
    "balance_difference",
    # valuation
    "npv",
]


class Task(BaseModel):
    """
    One benchmark task with a verified reference answer.

    Amounts are Decimals and are written to JSON as strings, so no value
    ever passes through binary floating point.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z]+-\d{3}$", description="Unique id, e.g. is-001.")
    category: Category
    metric: Metric = Field(description="Which figure the agent must produce.")
    prompt: str = Field(min_length=1, description="Exactly what the agent is asked.")
    inputs: dict[str, Decimal | list[Decimal]] = Field(
        description="The figures stated in the prompt, by name."
    )
    expected_answer: Decimal = Field(
        description="Reference answer computed by the calculations package."
    )
    tolerance: Decimal = Field(
        ge=0, description="Largest absolute difference that still passes."
    )
    unit: Literal["USD"] = "USD"

    @field_validator("expected_answer", "tolerance")
    @classmethod
    def _finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("must be finite")
        return value


class AgentResponse(BaseModel):
    """What an agent returned for one task."""

    model_config = ConfigDict(frozen=True)

    answer: Decimal | None = Field(
        default=None, description="Final numeric answer, or None if none was given."
    )
    explanation: str = ""
    error: str | None = Field(
        default=None, description="Why the agent produced no usable answer."
    )
    served_by: str | None = Field(
        default=None, description="Model that actually produced the answer."
    )
