"""The committed dataset must be valid, current and answerable."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from agent.financial_agent import ReferenceAgent
from evaluation.numerical_evaluator import evaluate
from evaluation.task_runner import load_tasks
from scripts.build_tasks import (
    SCHEMA_PATH,
    TASKS_PATH,
    build_tasks,
    render_schema,
    render_tasks_jsonl,
)


def test_dataset_file_matches_generator():
    # Guards against hand edits: answers must come from the calculations.
    assert TASKS_PATH.read_text(encoding="utf-8") == render_tasks_jsonl(build_tasks())


def test_schema_file_matches_model():
    assert SCHEMA_PATH.read_text(encoding="utf-8") == render_schema()


def test_dataset_loads_and_covers_every_category():
    tasks = load_tasks(TASKS_PATH)
    assert len(tasks) == 24
    assert Counter(t.category for t in tasks) == {
        "income_statement": 10,
        "balance_sheet": 7,
        "valuation": 7,
    }


def test_reference_agent_passes_every_task():
    agent = ReferenceAgent()
    for task in load_tasks(TASKS_PATH):
        assert evaluate(task, agent.run(task)).passed, task.id


def test_hand_checked_answers():
    # Worked out by hand, independently of the calculations package.
    expected = {
        "is-010": Decimal("21985.68"),   # 98765.43-45678.90-21000.50-3500.25-1200.10-5400
        "bs-007": Decimal("2150.00"),    # 91451.25 - (52651.25 + 36650.00)
        "val-001": Decimal("4.13"),      # -100 + 60/1.1 + 60/1.21
        "val-006": Decimal("-11324.80"), # -50000+12000+11520+10240+4915.20
    }
    by_id = {t.id: t for t in load_tasks(TASKS_PATH)}
    for task_id, answer in expected.items():
        assert by_id[task_id].expected_answer == answer, task_id


def test_prompts_state_every_input_value():
    for task in load_tasks(TASKS_PATH):
        values = task.inputs.get("cash_flows") or [
            v for v in task.inputs.values() if not isinstance(v, list)
        ]
        for value in values:
            assert f"{abs(value):,}" in task.prompt, (task.id, value)
