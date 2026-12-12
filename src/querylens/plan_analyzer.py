from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PlanIssue:
    code: str
    severity: str
    node_type: str
    relation: str | None
    detail: str
    recommendation: str


@dataclass(frozen=True)
class PlanReport:
    total_cost: float
    execution_time_ms: float | None
    node_count: int
    issues: list[PlanIssue]


def _walk_plan_node(
    node: dict[str, Any],
    issues: list[PlanIssue],
    seq_scan_row_threshold: int,
) -> int:
    count = 1
    node_type = str(node.get("Node Type", "Unknown"))
    relation = node.get("Relation Name")
    actual_rows = int(node.get("Actual Rows") or node.get("Plan Rows") or 0)
    rows_removed = int(node.get("Rows Removed by Filter") or 0)
    filter_expr = node.get("Filter")

    if node_type == "Seq Scan" and actual_rows >= seq_scan_row_threshold:
        filter_note = f" with filter `{filter_expr}`" if filter_expr else ""
        issues.append(
            PlanIssue(
                code="QP001",
                severity="warning",
                node_type=node_type,
                relation=relation,
                detail=f"Sequential scan on `{relation or 'table'}` returned {actual_rows} rows{filter_note}.",
                recommendation="Consider adding a selective B-tree or partial index on the filter/join columns.",
            )
        )

    if rows_removed >= 500 and rows_removed >= max(1, actual_rows) * 5:
        issues.append(
            PlanIssue(
                code="QP002",
                severity="warning",
                node_type=node_type,
                relation=relation,
                detail=(
                    f"High filter discard ratio on `{relation or node_type}`: "
                    f"{rows_removed} rows discarded vs {actual_rows} kept."
                ),
                recommendation="Create a composite or partial index matching the filter predicate.",
            )
        )

    if node_type == "Sort" and str(node.get("Sort Space Type", "")).lower() == "disk":
        used_kb = node.get("Sort Space Used", "unknown")
        issues.append(
            PlanIssue(
                code="QP003",
                severity="error",
                node_type=node_type,
                relation=relation,
                detail=f"Sort spilled to disk ({used_kb} kB) due to insufficient work_mem.",
                recommendation="Add an index matching the ORDER BY direction or raise session work_mem.",
            )
        )

    for child in node.get("Plans") or []:
        if isinstance(child, dict):
            count += _walk_plan_node(child, issues, seq_scan_row_threshold)

    return count


def analyze_explain_json(
    explain_payload: list[dict[str, Any]] | dict[str, Any],
    seq_scan_row_threshold: int = 1000,
) -> PlanReport:
    """
    Analyzes PostgreSQL `EXPLAIN (ANALYZE, FORMAT JSON)` output for bottlenecks.
    """
    root_wrapper = explain_payload[0] if isinstance(explain_payload, list) else explain_payload
    if not isinstance(root_wrapper, dict) or "Plan" not in root_wrapper:
        raise ValueError("Expected PostgreSQL EXPLAIN JSON object containing a top-level 'Plan' key.")

    root_plan = root_wrapper["Plan"]
    issues: list[PlanIssue] = []
    node_count = _walk_plan_node(root_plan, issues, seq_scan_row_threshold)

    return PlanReport(
        total_cost=float(root_plan.get("Total Cost") or 0.0),
        execution_time_ms=(
            float(root_wrapper["Execution Time"])
            if "Execution Time" in root_wrapper and root_wrapper["Execution Time"] is not None
            else None
        ),
        node_count=node_count,
        issues=issues,
    )
