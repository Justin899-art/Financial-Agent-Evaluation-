"""
Run an agent on the benchmark and print its scorecard.

    python -m scripts.run_evaluation --agent reference
    python -m scripts.run_evaluation --agent claude --output results.json

Exit codes: 0 = meets the deploy thresholds, 1 = does not, 2 = bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from agent.financial_agent import DEFAULT_CLAUDE_MODEL, ClaudeAgent, ReferenceAgent
from evaluation.numerical_evaluator import TaskResult, evaluate
from evaluation.scoring import Scorecard, Thresholds, score
from evaluation.task_runner import TaskFileError, TaskRun, load_tasks, run_tasks

DEFAULT_TASKS = Path(__file__).resolve().parent.parent / "datasets" / "tasks.jsonl"


def _build_agent(args: argparse.Namespace):
    if args.agent == "reference":
        return ReferenceAgent()
    return ClaudeAgent(model=args.model, effort=args.effort)


def _report(agent_name: str, runs: list[TaskRun], results: list[TaskResult],
            card: Scorecard) -> dict:
    return {
        "agent": agent_name,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "thresholds": {
            "min_pass_rate": card.thresholds.min_pass_rate,
            "min_category_pass_rate": card.thresholds.min_category_pass_rate,
        },
        "scorecard": {
            "total": card.total,
            "passed": card.passed,
            "pass_rate": round(card.pass_rate, 4),
            "deploy": card.deploy,
            "reasons": card.reasons,
            "by_category": {
                name: {"total": c.total, "passed": c.passed,
                       "pass_rate": round(c.pass_rate, 4)}
                for name, c in card.by_category.items()
            },
            "failures_by_kind": card.failures_by_kind,
        },
        "results": [
            {
                "task_id": r.task_id,
                "category": r.category,
                "metric": r.metric,
                "passed": r.passed,
                "expected": str(r.expected),
                "answer": None if r.answer is None else str(r.answer),
                "abs_error": None if r.abs_error is None else str(r.abs_error),
                "failure": r.failure,
                "detail": r.detail,
                "served_by": run.response.served_by,
                "seconds": round(run.seconds, 3),
            }
            for run, r in zip(runs, results, strict=True)
        ],
    }


def _print_scorecard(agent_name: str, card: Scorecard) -> None:
    print(f"\nAgent: {agent_name}")
    print(f"Overall: {card.passed}/{card.total} passed ({card.pass_rate:.1%})")
    for name, cat in card.by_category.items():
        print(f"  {name:<18} {cat.passed:>3}/{cat.total:<3} ({cat.pass_rate:.1%})")
    if card.failures_by_kind:
        kinds = ", ".join(f"{k}: {v}" for k, v in card.failures_by_kind.items())
        print(f"Failures: {kinds}")
    print("Decision:", "DEPLOY" if card.deploy else "DO NOT DEPLOY")
    for reason in card.reasons:
        print(f"  - {reason}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the financial agent benchmark.")
    parser.add_argument("--agent", choices=["reference", "claude"], default="reference")
    parser.add_argument("--model", default=DEFAULT_CLAUDE_MODEL,
                        help=f"Claude model id (default {DEFAULT_CLAUDE_MODEL}).")
    parser.add_argument("--effort", default="high",
                        choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--tasks", type=Path, default=DEFAULT_TASKS)
    parser.add_argument("--output", type=Path, help="Write the full results as JSON.")
    parser.add_argument("--min-pass-rate", type=float, default=0.95)
    parser.add_argument("--min-category-pass-rate", type=float, default=0.90)
    args = parser.parse_args(argv)

    try:
        tasks = load_tasks(args.tasks)
        thresholds = Thresholds(args.min_pass_rate, args.min_category_pass_rate)
    except (TaskFileError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    agent = _build_agent(args)

    def progress(run: TaskRun) -> None:
        status = "error" if run.response.error else "done"
        print(f"  {run.task.id}: {status} ({run.seconds:.1f}s)", file=sys.stderr)

    runs = run_tasks(agent, tasks, on_result=progress)
    results = [evaluate(run.task, run.response) for run in runs]
    card = score(results, thresholds)

    _print_scorecard(agent.name, card)
    if args.output:
        args.output.write_text(
            json.dumps(_report(agent.name, runs, results, card), indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nFull results: {args.output}")

    return 0 if card.deploy else 1


if __name__ == "__main__":
    sys.exit(main())
