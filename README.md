# Financial-Agent-Evaluation-
Production-oriented benchmark for evaluating AI financial agents on numerical accuracy, tool use, reasoning, grounding, safety, and reliability. Utilized for finance professionals utilizing AI as well as high-level executives in the industry. This bench agent runs AI agents through realistic finance tasks across valuation, forecasting, financial statements, and scenario planning. It scores every answer on six dimensions: numerical accuracy, tool use, reasoning, grounding, safety, and reliability. The result is a scorecard that shows where an agent fails, not just a single accuracy number.
# Executive Summary
CFO Bench evaluates whether AI financial agents produce accurate, grounded, and decision-useful analysis across valuation, forecasting, financial statements, and scenario planning. AI agents can produce financial analysis that reads well and is wrong: a miscalculated figure, an assumption nobody stated, a number that can't be traced to a source. In finance, one bad number can move a decision. General-purpose benchmarks don't catch this because they test broad reasoning, not financial rigor.

CFO Bench closes that gap. Each of its 24 tasks has a verified reference answer, a tolerance, and required evidence. Agents are scored against these checks, and results roll up into per-dimension pass/fail thresholds that support a deploy or don't-deploy decision.

1. Business Objective
Reduce financial-analysis risk by detecting calculation errors, unsupported assumptions, incorrect tool usage, hallucinations, and overconfident conclusions before deployment.

2. Core Evaluation Areas
- Valuation and forecasting accuracy
- Formula and financial-statement integrity
- Tool selection and execution
- Data grounding and assumption transparency
- Scenario and sensitivity analysis
- Uncertainty and risk communication

3. Methodology
The framework combines deterministic Python calculations, benchmark datasets, adversarial cases, trajectory analysis, automated scoring, and regression testing. Furthermore, CFO Bench evaluates agents with a repeatable pipeline in which every step is checked by code wherever possible, so results don't depend on a model grading its own work.

4. Output
Each evaluation produces a performance scorecard, failure classification, root-cause analysis, and recommended remediation. 

5. Technology
Python, Pydantic, httpx, pytest, ruff and GitHub Actions. The Claude adapter uses the Anthropic Python SDK.

6. Analyst Perspective
The objective is not merely to generate fluent answers, but to determine whether AI-generated financial analysis is mathematically correct, economically reasonable, transparent, and suitable for decision-making.

# Quickstart

```bash
pip install -r requirements-dev.txt
python -m scripts.run_evaluation --agent reference
```

The reference agent answers with the deterministic calculations and always scores 100%; it checks that the pipeline and dataset agree.

To benchmark Claude:

```bash
pip install -r requirements-agents.txt
ant auth login   # or set ANTHROPIC_API_KEY
python -m scripts.run_evaluation --agent claude --output results.json
```

Each run makes one API request per task (24 in total), billed to your Anthropic account. Options: `--model`, `--effort`, `--min-pass-rate`, `--min-category-pass-rate`. The exit code is 0 when the agent meets the deploy thresholds and 1 when it does not, so a run can gate a deployment.

To benchmark another model, write a class with a `name` and a `run(task) -> AgentResponse` method (see `agent/financial_agent.py`).

# Dataset

`datasets/tasks.jsonl` holds 24 tasks: 10 income statement, 7 balance sheet and 7 NPV. Every reference answer is computed by the `calculations` package, and CI fails if the file is edited by hand. To add tasks, edit the scenarios in `scripts/build_tasks.py`, then run `python -m scripts.build_tasks`.

# Status

Phase 1 (numerical accuracy) is complete. Grounding, trajectory and safety evaluation, adversarial tasks and the Markdown report are planned.
