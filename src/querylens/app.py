from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from querylens import __version__
from querylens.advisor import recommend_indexes
from querylens.diff import diff_plans
from querylens.introspect import introspect_schema, run_safe_explain
from querylens.linter import lint_migration_sql
from querylens.plan_analyzer import PlanReport, analyze_explain_json

app = FastAPI(
    title="QueryLens API",
    version=__version__,
    description="PostgreSQL EXPLAIN plan analyzer, schema inspector, and SQL migration safety linter.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class LintRequest(BaseModel):
    sql: str = Field(..., min_length=1, description="SQL migration script to inspect")


class AnalyzePlanRequest(BaseModel):
    explain_json: list[dict[str, Any]] | dict[str, Any]
    seq_scan_row_threshold: int = Field(default=1000, ge=1)


class IntrospectRequest(BaseModel):
    dsn: str = Field(..., min_length=10, description="PostgreSQL connection string")
    schema_name: str = Field(default="public", min_length=1)


class SafeExplainRequest(BaseModel):
    dsn: str = Field(..., min_length=10)
    query: str = Field(..., min_length=1)
    analyze: bool = False
    timeout_ms: int = Field(default=3000, ge=100, le=30000)
    seq_scan_row_threshold: int = Field(default=1000, ge=1)


class DiffPlansRequest(BaseModel):
    before_explain: list[dict[str, Any]] | dict[str, Any]
    after_explain: list[dict[str, Any]] | dict[str, Any]
    regression_threshold_pct: float = Field(default=10.0, ge=0.0)


def _serialize_plan_report(report: PlanReport) -> dict[str, Any]:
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

    return _serialize_plan_report(report)


@app.post("/api/v1/diff-plans")
def diff_query_plans(payload: DiffPlansRequest) -> dict[str, Any]:
    try:
        diff = diff_plans(
            payload.before_explain,
            payload.after_explain,
            regression_threshold_pct=payload.regression_threshold_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "verdict": diff.verdict,
        "before_cost": diff.before_cost,
        "after_cost": diff.after_cost,
        "cost_delta": diff.cost_delta,
        "cost_pct_change": diff.cost_pct_change,
        "before_time_ms": diff.before_time_ms,
        "after_time_ms": diff.after_time_ms,
        "time_delta_ms": diff.time_delta_ms,
        "resolved_issue_codes": diff.resolved_issue_codes,
        "new_issue_codes": diff.new_issue_codes,
    }


@app.post("/api/v1/advise")
def advise_indexes(payload: AnalyzePlanRequest) -> dict[str, Any]:
    try:
        recs = recommend_indexes(payload.explain_json)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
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
    }


@app.post("/api/v1/introspect")
def introspect_database(payload: IntrospectRequest) -> dict[str, Any]:
    try:
        snapshot = introspect_schema(payload.dsn, schema=payload.schema_name)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return snapshot.to_dict()


@app.post("/api/v1/explain")
def explain_query(payload: SafeExplainRequest) -> dict[str, Any]:
    try:
        report = run_safe_explain(
            dsn=payload.dsn,
            query=payload.query,
            analyze=payload.analyze,
            timeout_ms=payload.timeout_ms,
            seq_scan_row_threshold=payload.seq_scan_row_threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return _serialize_plan_report(report)


@app.post("/api/v1/diff-plans")
def diff_query_plans(payload: DiffPlansRequest) -> dict[str, Any]:
    try:
        diff = diff_plans(
            payload.before_explain,
            payload.after_explain,
            regression_threshold_pct=payload.regression_threshold_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "verdict": diff.verdict,
        "before_cost": diff.before_cost,
        "after_cost": diff.after_cost,
        "cost_delta": diff.cost_delta,
        "cost_pct_change": diff.cost_pct_change,
        "before_time_ms": diff.before_time_ms,
        "after_time_ms": diff.after_time_ms,
        "time_delta_ms": diff.time_delta_ms,
        "resolved_issue_codes": diff.resolved_issue_codes,
        "new_issue_codes": diff.new_issue_codes,
    }


_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="studio")
