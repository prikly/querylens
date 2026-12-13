from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from querylens.linter import LintFinding, Severity


@dataclass(frozen=True)
class IndexRecommendation:
    table: str
    columns: list[str]
    suggested_ddl: str
    reason: str


_FILTER_COL_RE = re.compile(
    r"\b([a-z_][a-z0-9_]*)\s*(?:=|<>|!=|<|<=|>|>=|~~|IS\s+(?:NOT\s+)?NULL|\bIN\b)",
    re.IGNORECASE,
)
_SQL_RESERVED = {"and", "or", "not", "null", "true", "false", "text", "int", "integer", "uuid", "any"}


def extract_filter_columns(filter_expr: str) -> list[str]:
    """Extracts candidate column identifiers from a PostgreSQL EXPLAIN Filter expression."""
    seen: list[str] = []
    for match in _FILTER_COL_RE.finditer(filter_expr):
        col = match.group(1).lower()
        if col not in _SQL_RESERVED and col not in seen:
            seen.append(col)
    return seen


def _collect_recommendations(
    node: dict[str, Any],
    seen_keys: set[tuple[str, tuple[str, ...]]],
    recs: list[IndexRecommendation],
    min_rows: int,
) -> None:
    node_type = str(node.get("Node Type", ""))
    relation = node.get("Relation Name")
    filter_expr = node.get("Filter")
    rows_scanned = int(node.get("Actual Rows") or node.get("Plan Rows") or 0) + int(
        node.get("Rows Removed by Filter") or 0
    )

    if node_type == "Seq Scan" and relation and filter_expr and rows_scanned >= min_rows:
        cols = extract_filter_columns(str(filter_expr))
        if cols:
            key = (str(relation), tuple(cols))
            if key not in seen_keys:
                seen_keys.add(key)
                idx_name = f"idx_{relation}_{'_'.join(cols)}"[:63]
                cols_sql = ", ".join(cols)
                recs.append(
                    IndexRecommendation(
                        table=str(relation),
                        columns=cols,
                        suggested_ddl=f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {idx_name} ON {relation} ({cols_sql});",
                        reason=(
                            f"Sequential scan on `{relation}` processed {rows_scanned} rows "
                            f"filtering on ({cols_sql})."
                        ),
                    )
                )

    for child in node.get("Plans") or []:
        if isinstance(child, dict):
            _collect_recommendations(child, seen_keys, recs, min_rows)


def recommend_indexes(
    explain_payload: list[dict[str, Any]] | dict[str, Any],
    min_rows: int = 500,
) -> list[IndexRecommendation]:
    """Generates concurrent index recommendations from Seq Scan filter predicates."""
    root_wrapper = explain_payload[0] if isinstance(explain_payload, list) else explain_payload
    if not isinstance(root_wrapper, dict) or "Plan" not in root_wrapper:
        raise ValueError("Expected PostgreSQL EXPLAIN JSON object containing a top-level 'Plan' key.")

    recs: list[IndexRecommendation] = []
    _collect_recommendations(root_wrapper["Plan"], set(), recs, min_rows)
    return recs


def format_lint_markdown(findings: list[LintFinding], source_name: str = "migration.sql") -> str:
    """Formats migration lint findings into a GitHub PR comment-ready Markdown report."""
    if not findings:
        return f"### QueryLens Migration Check — `{source_name}`\n\nNo lock hazards or destructive statements detected."

    errors = sum(1 for f in findings if f.severity == Severity.ERROR)
    warnings = sum(1 for f in findings if f.severity == Severity.WARNING)
    lines = [
        f"### QueryLens Migration Check — `{source_name}`",
        "",
        f"- **Errors:** {errors} · **Warnings:** {warnings}",
        "",
        "| Rule | Severity | Stmt | Finding | Suggested Fix |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]
    for f in findings:
        lines.append(
            f"| `{f.rule_id}` | {f.severity.value.upper()} | #{f.statement_index} | {f.message} | {f.suggestion} |"
        )
    return "\n".join(lines)
