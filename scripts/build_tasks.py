"""
Build datasets/tasks.jsonl and datasets/task_schema.json.

Every reference answer is computed with the calculations package, never
typed by hand. Edit the scenarios below, then run:

    python -m scripts.build_tasks           # rewrite the dataset files
    python -m scripts.build_tasks --check   # fail if they are out of date (CI)
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from agent.financial_agent import reference_answer
from agent.schemas import Task

ROOT = Path(__file__).resolve().parent.parent
TASKS_PATH = ROOT / "datasets" / "tasks.jsonl"
SCHEMA_PATH = ROOT / "datasets" / "task_schema.json"

CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")

D = Decimal

# --- Scenarios --------------------------------------------------------------

INCOME_STATEMENTS = {
    "a profitable manufacturer": {
        "revenue": D("1250000"),
        "cost_of_goods_sold": D("475000"),
        "operating_expenses": D("310000"),
        "depreciation_amortization": D("95000"),
        "interest_expense": D("42000"),
        "income_tax_expense": D("82000"),
    },
    "a loss-making startup": {
        "revenue": D("480000"),
        "cost_of_goods_sold": D("390000"),
        "operating_expenses": D("150000"),
        "depreciation_amortization": D("30000"),
        "interest_expense": D("12000"),
        "income_tax_expense": D("0"),
    },
    "a small retailer": {
        "revenue": D("98765.43"),
        "cost_of_goods_sold": D("45678.90"),
        "operating_expenses": D("21000.50"),
        "depreciation_amortization": D("3500.25"),
        "interest_expense": D("1200.10"),
        "income_tax_expense": D("5400.00"),
    },
}

INCOME_STATEMENT_TASKS = [
    ("a profitable manufacturer", "gross_profit"),
    ("a profitable manufacturer", "ebitda"),
    ("a profitable manufacturer", "net_income"),
    ("a loss-making startup", "ebit"),
    ("a loss-making startup", "ebt"),
    ("a loss-making startup", "net_income"),
    ("a small retailer", "gross_profit"),
    ("a small retailer", "ebitda"),
    ("a small retailer", "ebit"),
    ("a small retailer", "net_income"),
]

BALANCE_SHEETS = {
    "a balanced balance sheet": {
        "cash_and_equivalents": D("50"),
        "accounts_receivable": D("80"),
        "inventory": D("60"),
        "other_current_assets": D("10"),
        "property_plant_equipment": D("300"),
        "other_non_current_assets": D("50"),
        "accounts_payable": D("40"),
        "other_current_liabilities": D("25"),
        "current_portion_debt": D("15"),
        "long_term_debt": D("120"),
        "other_non_current_liabilities": D("30"),
        "common_stock": D("200"),
        "retained_earnings": D("100"),
        "other_equity": D("20"),
    },
    "a balance sheet with a reporting error": {
        "cash_and_equivalents": D("12500.75"),
        "accounts_receivable": D("8300.20"),
        "inventory": D("0"),
        "other_current_assets": D("1450.00"),
        "property_plant_equipment": D("64000.00"),
        "other_non_current_assets": D("5200.30"),
        "accounts_payable": D("7300.40"),
        "other_current_liabilities": D("2100.00"),
        "current_portion_debt": D("4000.00"),
        "long_term_debt": D("38000.00"),
        "other_non_current_liabilities": D("1250.85"),
        "common_stock": D("25000.00"),
        "retained_earnings": D("12500.00"),
        "other_equity": D("-850.00"),
    },
}

BALANCE_SHEET_TASKS = [
    ("a balanced balance sheet", "total_current_assets"),
    ("a balanced balance sheet", "total_assets"),
    ("a balanced balance sheet", "total_liabilities"),
    ("a balanced balance sheet", "total_equity"),
    ("a balanced balance sheet", "balance_difference"),
    ("a balance sheet with a reporting error", "total_assets"),
    ("a balance sheet with a reporting error", "balance_difference"),
]

NPV_CASES = [
    ([D("-100"), D("60"), D("60")], D("0.10")),
    ([D("-1000"), D("400"), D("400"), D("400")], D("0.08")),
    ([D("100"), D("100")], D("0")),
    ([D("100"), D("100")], D("-0.50")),
    ([D("100"), D("50")], D("0.10")),
    ([D("-50000"), D("15000"), D("18000"), D("20000"), D("12000")], D("0.25")),
    ([D("-2500"), D("500"), D("600"), D("700"), D("800"), D("900"), D("1000")], D("0.07")),
]

# --- Prompt wording ---------------------------------------------------------

LABELS = {
    "revenue": "Revenue",
    "cost_of_goods_sold": "Cost of goods sold",
    "operating_expenses": "Operating expenses (excluding depreciation and amortization)",
    "depreciation_amortization": "Depreciation and amortization",
    "interest_expense": "Interest expense",
    "income_tax_expense": "Income tax expense",
    "cash_and_equivalents": "Cash and equivalents",
    "accounts_receivable": "Accounts receivable",
    "inventory": "Inventory",
    "other_current_assets": "Other current assets",
    "property_plant_equipment": "Property, plant and equipment",
    "other_non_current_assets": "Other non-current assets",
    "accounts_payable": "Accounts payable",
    "other_current_liabilities": "Other current liabilities",
    "current_portion_debt": "Current portion of long-term debt",
    "long_term_debt": "Long-term debt",
    "other_non_current_liabilities": "Other non-current liabilities",
    "common_stock": "Common stock",
    "retained_earnings": "Retained earnings",
    "other_equity": "Other equity",
}

QUESTIONS = {
    "gross_profit": "What is gross profit?",
    "ebitda": "What is EBITDA?",
    "ebit": "What is EBIT (operating income)?",
    "ebt": "What is earnings before tax?",
    "net_income": "What is net income?",
    "total_current_assets": "What are total current assets?",
    "total_assets": "What are total assets?",
    "total_liabilities": "What are total liabilities?",
    "total_equity": "What is total equity?",
    "balance_difference": (
        "What is total assets minus (total liabilities plus total equity)? "
        "Answer 0 if the balance sheet balances."
    ),
}


def _money(value: Decimal) -> str:
    return f"${value:,}" if value >= 0 else f"-${-value:,}"


def _statement_prompt(heading: str, inputs: dict[str, Decimal], metric: str) -> str:
    lines = "\n".join(f"- {LABELS[name]}: {_money(v)}" for name, v in inputs.items())
    return (
        f"{heading}\n{lines}\n\n{QUESTIONS[metric]} "
        "Answer in US dollars, rounded to 2 decimal places."
    )


def _npv_prompt(cash_flows: list[Decimal], rate: Decimal) -> str:
    flows = "\n".join(
        f"- Year {t}: {_money(cf)}" for t, cf in enumerate(cash_flows)
    )
    percent = (rate * 100).normalize()
    return (
        "A project has these annual cash flows (year 0 is today and is not "
        f"discounted):\n{flows}\n\nThe annual discount rate is {percent:f}%. "
        "What is the net present value? Answer in US dollars, rounded to 2 "
        "decimal places."
    )


def _task(task_id: str, category: str, metric: str, prompt: str, inputs: dict) -> Task:
    expected = reference_answer(metric, inputs).quantize(CENT, rounding=ROUND_HALF_UP)
    return Task(
        id=task_id,
        category=category,
        metric=metric,
        prompt=prompt,
        inputs=inputs,
        expected_answer=expected,
        tolerance=TOLERANCE,
    )


def build_tasks() -> list[Task]:
    """Return every task, in a fixed order."""

    tasks: list[Task] = []

    for n, (company, metric) in enumerate(INCOME_STATEMENT_TASKS, start=1):
        inputs = INCOME_STATEMENTS[company]
        heading = f"Annual income statement figures for {company}:"
        tasks.append(
            _task(f"is-{n:03d}", "income_statement", metric,
                  _statement_prompt(heading, inputs, metric), inputs)
        )

    for n, (sheet, metric) in enumerate(BALANCE_SHEET_TASKS, start=1):
        inputs = BALANCE_SHEETS[sheet]
        heading = "Year-end balance sheet line items:"
        tasks.append(
            _task(f"bs-{n:03d}", "balance_sheet", metric,
                  _statement_prompt(heading, inputs, metric), inputs)
        )

    for n, (cash_flows, rate) in enumerate(NPV_CASES, start=1):
        inputs = {"cash_flows": cash_flows, "discount_rate": rate}
        tasks.append(
            _task(f"val-{n:03d}", "valuation", "npv",
                  _npv_prompt(cash_flows, rate), inputs)
        )

    return tasks


def render_tasks_jsonl(tasks: list[Task]) -> str:
    return "".join(
        json.dumps(task.model_dump(mode="json"), ensure_ascii=False) + "\n"
        for task in tasks
    )


def render_schema() -> str:
    return json.dumps(Task.model_json_schema(mode="serialization"), indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit 1 if the dataset files differ from what would be generated.",
    )
    args = parser.parse_args(argv)

    expected = {
        TASKS_PATH: render_tasks_jsonl(build_tasks()),
        SCHEMA_PATH: render_schema(),
    }

    if args.check:
        stale = [
            path.relative_to(ROOT).as_posix()
            for path, content in expected.items()
            if not path.exists() or path.read_text(encoding="utf-8") != content
        ]
        if stale:
            print(
                "Out of date: " + ", ".join(stale)
                + ". Run: python -m scripts.build_tasks",
                file=sys.stderr,
            )
            return 1
        print("Dataset files are up to date.")
        return 0

    for path, content in expected.items():
        path.write_text(content, encoding="utf-8")
        print(f"Wrote {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
