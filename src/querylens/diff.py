from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from querylens.plan_analyzer import analyze_explain_json


@dataclass(frozen=True)
class PlanDiffReport:
    verdict: str
    before_cost: float
    after_cost: float
    cost_delta: float
    cost_pct_change: float
    before_time_ms: float | None
    after_time_ms: float | None
    time_delta_ms: float | None
    resolved_issue_codes: list[str]
    new_issue_codes: list[str]


def diff_plans(
    before_explain: list[dict[str, Any]] | dict[str, Any],
    after_explain: list[dict[str, Any]] | dict[str, Any],
    regression_threshold_pct: float = 10.0,
) -> PlanDiffReport:
    """
    Compares two PostgreSQL EXPLAIN JSON snapshots (e.g. before vs after migration/index)
    and flags cost or bottleneck regressions.
    """
    before = analyze_explain_json(before_explain)
    after = analyze_explain_json(after_explain)

    cost_delta = round(after.total_cost - before.total_cost, 2)
    cost_pct = round(
        ((after.total_cost - before.total_cost) / before.total_cost) * 100.0, 2
    ) if before.total_cost > 0 else 0.0

    time_delta: float | None = None
    if before.execution_time_ms is not None and after.execution_time_ms is not None:
        time_delta = round(after.execution_time_ms - before.execution_time_ms, 2)

    before_codes = {i.code for i in before.issues}
    after_codes = {i.code for i in after.issues}
    resolved = sorted(before_codes - after_codes)
    new_issues = sorted(after_codes - before_codes)

    if new_issues or cost_pct > regression_threshold_pct:
        verdict = "regressed"
    elif resolved or cost_pct < -regression_threshold_pct:
        verdict = "improved"
    else:
        verdict = "unchanged"

    return PlanDiffReport(
        verdict=verdict,
        before_cost=before.total_cost,
        after_cost=after.total_cost,
        cost_delta=cost_delta,
        cost_pct_change=cost_pct,
        before_time_ms=before.execution_time_ms,
        after_time_ms=after.execution_time_ms,
        time_delta_ms=time_delta,
        resolved_issue_codes=resolved,
        new_issue_codes=new_issues,
    )
