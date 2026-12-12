from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from querylens import __version__
from querylens.linter import lint_migration_sql
from querylens.plan_analyzer import analyze_explain_json

app = FastAPI(
    title="QueryLens API",
    version=__version__,
    description="PostgreSQL EXPLAIN plan analyzer and SQL migration safety linter.",
)


class LintRequest(BaseModel):
    sql: str = Field(..., min_length=1, description="SQL migration script to inspect")


class AnalyzePlanRequest(BaseModel):
    explain_json: list[dict[str, Any]] | dict[str, Any]
    seq_scan_row_threshold: int = Field(default=1000, ge=1)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/api/v1/lint")
def lint_sql(payload: LintRequest) -> dict[str, Any]:
    findings = lint_migration_sql(payload.sql)
    has_errors = any(f.severity.value == "error" for f in findings)
    return {
        "safe": not has_errors,
        "finding_count": len(findings),
        "findings": [
            {
                "rule_id": f.rule_id,
                "severity": f.severity.value,
                "statement_index": f.statement_index,
                "message": f.message,
                "suggestion": f.suggestion,
                "snippet": f.snippet,
            }
            for f in findings
        ],
    }


@app.post("/api/v1/analyze-plan")
def analyze_plan(payload: AnalyzePlanRequest) -> dict[str, Any]:
    try:
        report = analyze_explain_json(
            payload.explain_json,
            seq_scan_row_threshold=payload.seq_scan_row_threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "total_cost": report.total_cost,
        "execution_time_ms": report.execution_time_ms,
        "node_count": report.node_count,
        "issue_count": len(report.issues),
        "issues": [
            {
                "code": issue.code,
                "severity": issue.severity,
                "node_type": issue.node_type,
                "relation": issue.relation,
                "detail": issue.detail,
                "recommendation": issue.recommendation,
            }
            for issue in report.issues
        ],
    }
