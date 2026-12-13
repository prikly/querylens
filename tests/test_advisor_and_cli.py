import json
from pathlib import Path

from fastapi.testclient import TestClient

from querylens.advisor import format_lint_markdown, recommend_indexes
from querylens.app import app
from querylens.cli import main as cli_main
from querylens.linter import lint_migration_sql

client = TestClient(app)


def test_recommends_concurrent_indexes_from_seq_scan_filters() -> None:
    explain = [
        {
            "Plan": {
                "Node Type": "Seq Scan",
                "Relation Name": "jobs",
                "Actual Rows": 120,
                "Rows Removed by Filter": 9800,
                "Filter": "((queue_name = 'emails'::text) AND (status = 'pending'::text))",
            }
        }
    ]
    recs = recommend_indexes(explain)
    assert len(recs) == 1
    assert recs[0].table == "jobs"
    assert recs[0].columns == ["queue_name", "status"]
    assert "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_jobs_queue_name_status ON jobs (queue_name, status);" == recs[0].suggested_ddl


def test_advise_endpoint_returns_index_recommendations() -> None:
    res = client.post(
        "/api/v1/advise",
        json={
            "explain_json": [
                {
                    "Plan": {
                        "Node Type": "Seq Scan",
                        "Relation Name": "orders",
                        "Actual Rows": 1500,
                        "Filter": "(customer_id = 42)",
                    }
                }
            ]
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 1
    assert body["recommendations"][0]["columns"] == ["customer_id"]


def test_markdown_pr_report_and_cli_exit_codes(tmp_path: Path, capsys) -> None:
    unsafe_sql = tmp_path / "002_unsafe.sql"
    unsafe_sql.write_text("CREATE INDEX idx_bad ON users (email);", encoding="utf-8")

    safe_sql = tmp_path / "003_safe.sql"
    safe_sql.write_text("CREATE INDEX CONCURRENTLY idx_ok ON users (email);", encoding="utf-8")

    md = format_lint_markdown(lint_migration_sql(unsafe_sql.read_text()), source_name="002_unsafe.sql")
    assert "QL001" in md
    assert "| Rule |" in md

    assert cli_main(["check", str(safe_sql), "--format", "json"]) == 0
    safe_out = json.loads(capsys.readouterr().out)
    assert safe_out["safe"] is True

    assert cli_main(["check", str(unsafe_sql), "--format", "json"]) == 1
    unsafe_out = json.loads(capsys.readouterr().out)
    assert unsafe_out["safe"] is False
