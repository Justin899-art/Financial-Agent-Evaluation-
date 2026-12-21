"""Load tasks from JSONL and run an agent over them."""
from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from agent.financial_agent import Agent
from agent.schemas import AgentResponse, Task


class TaskFileError(ValueError):
    """A task file is malformed; the message names the line."""


def load_tasks(path: str | Path) -> list[Task]:
    """
    Read and validate a JSONL task file.

    Raises:
        TaskFileError: On invalid JSON, a task that fails validation,
            a duplicate id, or a file with no tasks.
    """

    path = Path(path)
    tasks: list[Task] = []
    seen: set[str] = set()

    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                task = Task.model_validate(json.loads(line))
            except json.JSONDecodeError as exc:
                raise TaskFileError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            except ValidationError as exc:
                raise TaskFileError(f"{path}:{line_no}: invalid task: {exc}") from exc
            if task.id in seen:
                raise TaskFileError(f"{path}:{line_no}: duplicate task id {task.id!r}")
            seen.add(task.id)
            tasks.append(task)

    if not tasks:
        raise TaskFileError(f"{path}: no tasks found")
    return tasks


@dataclass(frozen=True)
class TaskRun:
    """One agent attempt at one task."""

    task: Task
    response: AgentResponse
    seconds: float


def run_tasks(
    agent: Agent,
    tasks: Iterable[Task],
    on_result: Callable[[TaskRun], None] | None = None,
) -> list[TaskRun]:
    """
    Run ``agent`` on each task in order.

    An exception from the agent is recorded as that task's error, so one
    failure never stops the run.
    """

    runs: list[TaskRun] = []
    for task in tasks:
        started = time.perf_counter()
        try:
            response = agent.run(task)
        except Exception as exc:  # noqa: BLE001 - any agent failure is a result
            response = AgentResponse(error=f"{type(exc).__name__}: {exc}")
        run = TaskRun(task, response, time.perf_counter() - started)
        runs.append(run)
        if on_result is not None:
            on_result(run)
    return runs
