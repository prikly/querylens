from fastapi.testclient import TestClient

from querylens.app import app

client = TestClient(app)


def test_health_endpoint() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_lint_endpoint_flags_destructive_sql() -> None:
    res = client.post("/api/v1/lint", json={"sql": "DROP TABLE legacy_users;"})
    assert res.status_code == 200
    body = res.json()
    assert body["safe"] is False
    assert body["findings"][0]["rule_id"] == "QL002"
