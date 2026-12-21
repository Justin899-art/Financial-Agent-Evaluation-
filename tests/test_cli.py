"""End-to-end: the CLI runs the reference agent over the real dataset."""
from __future__ import annotations

import json

from scripts import build_tasks, run_evaluation


def test_reference_run_deploys_and_writes_report(tmp_path, capsys):
    output = tmp_path / "results.json"
    assert run_evaluation.main(["--agent", "reference", "--output", str(output)]) == 0
    assert "Decision: DEPLOY" in capsys.readouterr().out

    report = json.loads(output.read_text())
    assert report["scorecard"]["passed"] == report["scorecard"]["total"] == 24
    assert all(r["passed"] for r in report["results"])


def test_bad_task_file_exits_2(tmp_path, capsys):
    bad = tmp_path / "tasks.jsonl"
    bad.write_text("{oops\n")
    assert run_evaluation.main(["--tasks", str(bad)]) == 2
    assert "invalid JSON" in capsys.readouterr().err


def test_build_tasks_check_passes_on_committed_files():
    assert build_tasks.main(["--check"]) == 0
