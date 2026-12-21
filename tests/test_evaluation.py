"""Tests for the task loader, runner, evaluator and scoring."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from agent.schemas import AgentResponse, Task
from evaluation.numerical_evaluator import evaluate
from evaluation.scoring import Thresholds, score
from evaluation.task_runner import TaskFileError, load_tasks, run_tasks


def make_task(task_id="is-001", category="income_statement", expected="100.00",
              tolerance="0.01") -> Task:
    return Task(
        id=task_id,
        category=category,
        metric="gross_profit",
        prompt="What is gross profit?",
        inputs={"revenue": Decimal("150"), "cost_of_goods_sold": Decimal("50")},
        expected_answer=Decimal(expected),
        tolerance=Decimal(tolerance),
    )


# --- evaluator ---------------------------------------------------------------

@pytest.mark.parametrize("answer", ["100.00", "100", "100.01", "99.99"])
def test_answer_within_tolerance_passes(answer):
    result = evaluate(make_task(), AgentResponse(answer=Decimal(answer)))
    assert result.passed and result.failure is None


def test_answer_outside_tolerance_fails_with_error_size():
    result = evaluate(make_task(), AgentResponse(answer=Decimal("100.02")))
    assert not result.passed
    assert result.failure == "out_of_tolerance"
    assert result.abs_error == Decimal("0.02")


def test_agent_error_and_missing_answer_are_distinct_failures():
    assert evaluate(make_task(), AgentResponse(error="boom")).failure == "agent_error"
    assert evaluate(make_task(), AgentResponse()).failure == "no_answer"


def test_error_wins_even_if_an_answer_is_present():
    response = AgentResponse(answer=Decimal("100"), error="refusal (cyber)")
    assert evaluate(make_task(), response).failure == "agent_error"


# --- runner -----------------------------------------------------------------

class CrashOnSecond:
    name = "crashy"

    def __init__(self):
        self.calls = 0

    def run(self, task):
        self.calls += 1
        if self.calls == 2:
            raise RuntimeError("network down")
        return AgentResponse(answer=task.expected_answer)


def test_runner_records_agent_crash_and_continues():
    tasks = [make_task(f"is-00{n}") for n in (1, 2, 3)]
    runs = run_tasks(CrashOnSecond(), tasks)
    assert [r.response.error for r in runs] == [None, "RuntimeError: network down", None]


# --- loader -----------------------------------------------------------------

def write_lines(tmp_path, lines):
    path = tmp_path / "tasks.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def task_line(task_id="is-001"):
    return json.dumps(make_task(task_id).model_dump(mode="json"))


def test_loader_skips_blank_lines(tmp_path):
    path = write_lines(tmp_path, [task_line("is-001"), "", task_line("is-002")])
    assert [t.id for t in load_tasks(path)] == ["is-001", "is-002"]


@pytest.mark.parametrize(
    "lines, message",
    [
        (["{not json"], ":1: invalid JSON"),
        ([task_line(), task_line()], ":2: duplicate task id"),
        ([json.dumps({"id": "is-001"})], ":1: invalid task"),
        ([""], "no tasks found"),
    ],
)
def test_loader_reports_bad_lines(tmp_path, lines, message):
    with pytest.raises(TaskFileError, match=message):
        load_tasks(write_lines(tmp_path, lines))


def test_task_rejects_unknown_fields_and_bad_ids():
    data = make_task().model_dump(mode="json")
    with pytest.raises(ValueError):
        Task.model_validate({**data, "surprise": 1})
    with pytest.raises(ValueError):
        Task.model_validate({**data, "id": "Bad Id"})


# --- scoring ----------------------------------------------------------------

def results(passes_by_category):
    out = []
    n = 0
    for category, flags in passes_by_category.items():
        for ok in flags:
            n += 1
            task = make_task(f"x-{n:03d}", category)
            answer = task.expected_answer if ok else task.expected_answer + 5
            out.append(evaluate(task, AgentResponse(answer=answer)))
    return out


def test_all_pass_means_deploy():
    card = score(results({"income_statement": [True] * 5, "valuation": [True] * 5}))
    assert card.deploy and card.pass_rate == 1.0 and card.reasons == []


def test_weak_category_blocks_deploy_even_with_good_overall():
    card = score(
        results({"income_statement": [True] * 19, "valuation": [True, False]}),
        Thresholds(min_pass_rate=0.9, min_category_pass_rate=0.9),
    )
    assert card.pass_rate > 0.9
    assert not card.deploy
    assert card.reasons == ["valuation pass rate 50.0% is below 90.0%."]
    assert card.failures_by_kind == {"out_of_tolerance": 1}


def test_score_rejects_empty_results_and_bad_thresholds():
    with pytest.raises(ValueError):
        score([])
    with pytest.raises(ValueError):
        Thresholds(min_pass_rate=1.5)
