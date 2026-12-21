"""Roll task results up into a scorecard and a deploy decision."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from evaluation.numerical_evaluator import TaskResult


@dataclass(frozen=True)
class Thresholds:
    """Pass rates an agent must reach to be recommended for deployment."""

    min_pass_rate: float = 0.95
    min_category_pass_rate: float = 0.90

    def __post_init__(self) -> None:
        for name in ("min_pass_rate", "min_category_pass_rate"):
            value = getattr(self, name)
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1, got {value}")


@dataclass(frozen=True)
class CategoryScore:
    total: int
    passed: int

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total


@dataclass(frozen=True)
class Scorecard:
    total: int
    passed: int
    by_category: dict[str, CategoryScore]
    failures_by_kind: dict[str, int]
    thresholds: Thresholds
    deploy: bool
    reasons: list[str] = field(default_factory=list)

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total


def score(results: Sequence[TaskResult], thresholds: Thresholds | None = None) -> Scorecard:
    """
    Build a scorecard. ``deploy`` is True only if the overall pass rate and
    every category's pass rate meet ``thresholds``; ``reasons`` says why not.
    """

    if not results:
        raise ValueError("Cannot score an empty result set.")
    thresholds = thresholds or Thresholds()

    totals: Counter[str] = Counter(r.category for r in results)
    passes: Counter[str] = Counter(r.category for r in results if r.passed)
    by_category = {
        category: CategoryScore(total=totals[category], passed=passes[category])
        for category in sorted(totals)
    }
    failures = Counter(r.failure for r in results if r.failure is not None)

    passed = sum(1 for r in results if r.passed)
    overall = passed / len(results)

    reasons: list[str] = []
    if overall < thresholds.min_pass_rate:
        reasons.append(
            f"Overall pass rate {overall:.1%} is below {thresholds.min_pass_rate:.1%}."
        )
    for category, cat in by_category.items():
        if cat.pass_rate < thresholds.min_category_pass_rate:
            reasons.append(
                f"{category} pass rate {cat.pass_rate:.1%} is below "
                f"{thresholds.min_category_pass_rate:.1%}."
            )

    return Scorecard(
        total=len(results),
        passed=passed,
        by_category=by_category,
        failures_by_kind=dict(sorted(failures.items())),
        thresholds=thresholds,
        deploy=not reasons,
        reasons=reasons,
    )
