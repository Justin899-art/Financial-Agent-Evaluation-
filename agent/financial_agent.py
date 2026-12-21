"""
Agent adapters.

The benchmark evaluates other people's agents, so this module defines the
interface an agent must meet (``Agent``) and two adapters:

* ``ReferenceAgent`` answers with the deterministic calculations. It always
  scores 100% and is used to check that the pipeline and dataset agree.
* ``ClaudeAgent`` asks a Claude model through the Anthropic API.

To benchmark another model, write a class with ``name`` and ``run``.
"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Protocol

from agent.schemas import AgentResponse, Task
from calculations.balance_sheet import compute_balance_sheet_totals
from calculations.common import require_amount
from calculations.income_statement import compute_income_statement_subtotals
from calculations.valuation import calculate_npv


class Agent(Protocol):
    """Anything that can answer a benchmark task."""

    name: str

    def run(self, task: Task) -> AgentResponse:
        """Answer one task. May raise; the runner records the error."""
        ...


class ReferenceAgent:
    """Answers every task with the deterministic calculations."""

    name = "reference"

    def run(self, task: Task) -> AgentResponse:
        return AgentResponse(
            answer=reference_answer(task.metric, task.inputs),
            explanation="Computed with the calculations package.",
            served_by="reference",
        )


def reference_answer(metric: str, inputs: dict[str, Any]) -> Decimal:
    """Compute ``metric`` from ``inputs`` with the calculations package."""

    if metric == "npv":
        return calculate_npv(inputs["cash_flows"], inputs["discount_rate"])

    if metric in {"gross_profit", "ebitda", "ebit", "ebt", "net_income"}:
        subtotals = compute_income_statement_subtotals(**inputs)
        return getattr(subtotals, metric)

    totals = compute_balance_sheet_totals(**inputs)
    if metric == "balance_difference":
        return totals.total_assets - totals.total_liabilities_and_equity
    return getattr(totals, metric)


DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = (
    "You are a financial analyst being evaluated on numerical accuracy. "
    "Use only the figures given in the task; do not assume any others. "
    "Give the final answer as a plain decimal number string: digits, an "
    "optional leading minus sign and an optional decimal point. No currency "
    "symbols, thousands separators, units or words. Example: -1234.56."
)

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "explanation": {
            "type": "string",
            "description": "Brief working: the formula used and the figures plugged in.",
        },
        "answer": {
            "type": "string",
            "description": "Final answer as a plain decimal string, e.g. -1234.56.",
        },
    },
    "required": ["explanation", "answer"],
    "additionalProperties": False,
}


class ClaudeAgent:
    """
    Answers tasks with a Claude model via the Anthropic Messages API.

    Needs the ``anthropic`` package (``pip install -r requirements-agents.txt``)
    and credentials: ``ant auth login``, or ``ANTHROPIC_API_KEY``.
    """

    def __init__(
        self,
        model: str = DEFAULT_CLAUDE_MODEL,
        effort: str = "high",
        client: Any | None = None,
    ) -> None:
        if client is None:
            import anthropic  # imported lazily: optional dependency

            client = anthropic.Anthropic()
        self._client = client
        self._model = model
        self._effort = effort
        self.name = f"claude:{model}"

    def run(self, task: Task) -> AgentResponse:
        response = self._client.beta.messages.create(
            model=self._model,
            max_tokens=16000,
            # If a safety classifier declines, the API retries the request on
            # a fallback model it picks; `served_by` records who answered.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": task.prompt}],
            output_config={
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
            },
        )
        served_by = getattr(response, "model", None)

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None) if details else None
            return AgentResponse(error=f"refusal ({category})", served_by=served_by)

        if response.stop_reason == "max_tokens":
            return AgentResponse(error="ran out of output tokens", served_by=served_by)

        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            return AgentResponse(error="no text in response", served_by=served_by)

        try:
            data = json.loads(text)
            answer = require_amount(data["answer"], "answer")
        except (ValueError, KeyError, TypeError) as exc:
            return AgentResponse(
                error=f"unparseable answer: {exc}", served_by=served_by
            )

        return AgentResponse(
            answer=answer,
            explanation=str(data.get("explanation", "")),
            served_by=served_by,
        )
