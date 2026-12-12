import pytest

from querylens.plan_analyzer import analyze_explain_json


def test_flags_large_seq_scan_and_disk_sort() -> None:
    sample_explain = [
        {
            "Execution Time": 142.6,
            "Plan": {
                "Node Type": "Sort",
                "Total Cost": 4820.5,
                "Sort Space Type": "Disk",
                "Sort Space Used": 12400,
                "Plans": [
                    {
                        "Node Type": "Seq Scan",
                        "Relation Name": "events",
                        "Actual Rows": 2500,
                        "Rows Removed by Filter": 25000,
                        "Filter": "(status = 'failed'::text)",
                        "Total Cost": 3100.0,
                    }
                ],
            },
        }
    ]

    report = analyze_explain_json(sample_explain)
    codes = {issue.code for issue in report.issues}
    assert report.node_count == 2
    assert report.execution_time_ms == 142.6
    assert codes == {"QP001", "QP002", "QP003"}


def test_rejects_malformed_explain_payload() -> None:
    with pytest.raises(ValueError):
        analyze_explain_json({"not_a_plan": True})
