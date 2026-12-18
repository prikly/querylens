from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from querylens.advisor import format_lint_markdown, recommend_indexes
from querylens.diff import diff_plans
from querylens.linter import Severity, lint_migration_sql


def run_check(paths: list[str], output_format: str = "markdown") -> int:
    has_errors = False
    reports: list[dict[str, object]] = []

    for raw_path in paths:
        path = Path(raw_path)
        sql = path.read_text(encoding="utf-8")
        findings = lint_migration_sql(sql)
        if any(f.severity == Severity.ERROR for f in findings):
            has_errors = True

        if output_format == "json":
            reports.append(
                {
                    "file": str(path),
                    "findings": [
                        {
                            "rule_id": f.rule_id,
                            "severity": f.severity.value,
                            "statement_index": f.statement_index,
                            "message": f.message,
                            "suggestion": f.suggestion,
                        }
                        for f in findings
                    ],
                }
            )
        else:
            print(format_lint_markdown(findings, source_name=str(path)))
            print()

    if output_format == "json":
        print(json.dumps({"safe": not has_errors, "files": reports}, indent=2))

    return 1 if has_errors else 0


def run_advise(explain_path: str) -> int:
    payload = json.loads(Path(explain_path).read_text(encoding="utf-8"))
    recs = recommend_indexes(payload)
    print(
        json.dumps(
            {
                "count": len(recs),
                "recommendations": [
                    {
                        "table": r.table,
                        "columns": r.columns,
                        "suggested_ddl": r.suggested_ddl,
                        "reason": r.reason,
                    }
                    for r in recs
                ],
            },
            indent=2,
        )
    )
    return 0


def run_diff(before_path: str, after_path: str, threshold_pct: float = 10.0) -> int:
    before = json.loads(Path(before_path).read_text(encoding="utf-8"))
    after = json.loads(Path(after_path).read_text(encoding="utf-8"))
    report = diff_plans(before, after, regression_threshold_pct=threshold_pct)
    print(
        json.dumps(
            {
                "verdict": report.verdict,
                "before_cost": report.before_cost,
                "after_cost": report.after_cost,
                "cost_pct_change": report.cost_pct_change,
                "resolved_issue_codes": report.resolved_issue_codes,
                "new_issue_codes": report.new_issue_codes,
            },
            indent=2,
        )
    )
    return 1 if report.verdict == "regressed" else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="querylens", description="PostgreSQL safety & query advisor CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    check_p = sub.add_parser("check", help="Lint SQL migration files for lock hazards")
    check_p.add_argument("files", nargs="+", help="SQL migration file paths")
    check_p.add_argument("--format", choices=["markdown", "json"], default="markdown")

    advise_p = sub.add_parser("advise", help="Suggest concurrent indexes from EXPLAIN JSON")
    advise_p.add_argument("explain_file", help="Path to EXPLAIN (FORMAT JSON) file")

    diff_p = sub.add_parser("diff", help="Compare two EXPLAIN JSON plans for cost regressions")
    diff_p.add_argument("before_file", help="Baseline EXPLAIN JSON path")
    diff_p.add_argument("after_file", help="Updated EXPLAIN JSON path")
    diff_p.add_argument("--threshold", type=float, default=10.0)

    args = parser.parse_args(argv)
    if args.command == "check":
        return run_check(args.files, output_format=args.format)
    if args.command == "advise":
        return run_advise(args.explain_file)
    if args.command == "diff":
        return run_diff(args.before_file, args.after_file, threshold_pct=args.threshold)
    return 2


if __name__ == "__main__":
    sys.exit(main())
