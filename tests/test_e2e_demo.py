import os
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import psycopg

from querylens.app import app

TEST_DSN = os.environ.get("QUERYLENS_TEST_DSN", "postgresql://localhost:5432/postgres")
SEED_PATH = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.sql"
client = TestClient(app)


def test_e2e_seeded_ecommerce_workload_introspect_and_explain() -> None:
    schema_name = f"ql_demo_{uuid.uuid4().hex[:8]}"
    seed_sql = SEED_PATH.read_text(encoding="utf-8")

    with psycopg.connect(TEST_DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(f"CREATE SCHEMA {schema_name}")
            cur.execute(f"SET search_path TO {schema_name}")
            cur.execute(seed_sql)
            conn.commit()

    try:
        intro_res = client.post(
            "/api/v1/introspect",
            json={"dsn": TEST_DSN, "schema_name": schema_name},
        )
        assert intro_res.status_code == 200
        snap = intro_res.json()
        table_names = {t["name"] for t in snap["tables"]}
        assert table_names == {"customers", "products", "orders", "order_items", "events"}
        unused_names = {i["index_name"] for i in snap["unused_indexes"]}
        assert "idx_products_legacy_sku" in unused_names
        assert len(snap["foreign_keys"]) == 4

        explain_res = client.post(
            "/api/v1/explain",
            json={
                "dsn": TEST_DSN,
                "query": f"SELECT id FROM {schema_name}.events WHERE status = 'failed'",
                "analyze": True,
                "seq_scan_row_threshold": 100,
            },
        )
        assert explain_res.status_code == 200
        report = explain_res.json()
        assert report["issue_count"] >= 1
        assert any(i["code"] in {"QP001", "QP002"} for i in report["issues"])
    finally:
        with psycopg.connect(TEST_DSN) as conn:
            with conn.cursor() as cur:
                cur.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")
                conn.commit()
