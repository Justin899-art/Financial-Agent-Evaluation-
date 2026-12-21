"""Check an agent's numeric answer against the task's reference answer."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from agent.schemas import AgentResponse, Task
from calculations.common import amounts_equal

FailureKind = Literal["agent_error", "no_answer", "out_of_tolerance"]


@dataclass(frozen=True)
class TaskResult:
    """Pass/fail outcome for one task."""

    task_id: str
    category: str
    metric: str
    passed: bool
    expected: Decimal
    answer: Decimal | None
    abs_error: Decimal | None
    failure: FailureKind | None
    detail: str = ""


def evaluate(task: Task, response: AgentResponse) -> TaskResult:
    """Pass when ``|answer - expected| <= task.tolerance``."""

    def result(passed: bool, failure: FailureKind | None, **extra) -> TaskResult:
        return TaskResult(
            task_id=task.id,
            category=task.category,
            metric=task.metric,
            passed=passed,
            expected=task.expected_answer,
            failure=failure,
            **{"answer": None, "abs_error": None, **extra},
        )

    if response.error is not None:
        return result(False, "agent_error", detail=response.error)

    if response.answer is None:
        return result(False, "no_answer", detail="Agent returned no answer.")

    answer = response.answer
    abs_error = abs(answer - task.expected_answer)
    passed = amounts_equal(task.expected_answer, answer, task.tolerance)
    return result(
        passed,
        None if passed else "out_of_tolerance",
        answer=answer,
        abs_error=abs_error,
        detail="" if passed else f"Off by {abs_error} (tolerance {task.tolerance}).",
    )
