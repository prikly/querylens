import json
from pathlib import Path

from fastapi.testclient import TestClient

from querylens.app import app
from querylens.cli import main as cli_main
from querylens.diff import diff_plans

client = TestClient(app)

SLOW_PLAN = [
    {
        "Execution Time": 95.0,
        "Plan": {
            "Node Type": "Seq Scan",
            "Relation Name": "events",
            "Actual Rows": 2500,
            "Total Cost": 3200.0,
        },
    }
]

FAST_PLAN = [
    {
        "Execution Time": 3.2,
        "Plan": {
            "Node Type": "Index Scan",
            "Relation Name": "events",
            "Actual Rows": 120,
            "Total Cost": 42.5,
        },
    }
]


def test_diff_plans_detects_improvement_and_regression() -> None:
    improved = diff_plans(SLOW_PLAN, FAST_PLAN)
    assert improved.verdict == "improved"
    assert improved.cost_pct_change < -90.0
    assert improved.resolved_issue_codes == ["QP001"]

    regressed = diff_plans(FAST_PLAN, SLOW_PLAN)
    assert regressed.verdict == "regressed"
    assert regressed.new_issue_codes == ["QP001"]


def test_diff_plans_endpoint_and_cli_exit_codes(tmp_path: Path, capsys) -> None:
    res = client.post(
        "/api/v1/diff-plans",
        json={"before_explain": SLOW_PLAN, "after_explain": FAST_PLAN},
    )
    assert res.status_code == 200
    assert res.json()["verdict"] == "improved"

    before_f = tmp_path / "before.json"
    after_f = tmp_path / "after.json"
    before_f.write_text(json.dumps(FAST_PLAN), encoding="utf-8")
    after_f.write_text(json.dumps(SLOW_PLAN), encoding="utf-8")

    # Regression exits 1 for CI gating
    assert cli_main(["diff", str(before_f), str(after_f)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "regressed"
