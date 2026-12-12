import os
import uuid

import psycopg
import pytest

from querylens.introspect import introspect_schema, run_safe_explain, validate_readonly_query

TEST_DSN = os.environ.get("QUERYLENS_TEST_DSN", "postgresql://localhost:5432/postgres")


def test_readonly_query_validator_blocks_mutations() -> None:
    assert validate_readonly_query("SELECT id, name FROM users;") == "SELECT id, name FROM users"
    with pytest.raises(ValueError):
        validate_readonly_query("DELETE FROM users WHERE id = 1")
    with pytest.raises(ValueError):
        validate_readonly_query("SELECT 1; DROP TABLE users")


def test_introspects_live_postgres_schema_fks_and_unused_indexes() -> None:
    schema_name = f"ql_test_{uuid.uuid4().hex[:8]}"

    with psycopg.connect(TEST_DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(f"CREATE SCHEMA {schema_name}")
            cur.execute(
                f"""
                CREATE TABLE {schema_name}.customers (
                  id SERIAL PRIMARY KEY,
                  email TEXT NOT NULL UNIQUE
                );
                CREATE TABLE {schema_name}.orders (
                  id SERIAL PRIMARY KEY,
                  customer_id INT NOT NULL REFERENCES {schema_name}.customers(id),
                  status TEXT NOT NULL
                );
                CREATE INDEX idx_orders_status ON {schema_name}.orders(status);
                """
            )
            conn.commit()

    try:
        snapshot = introspect_schema(TEST_DSN, schema=schema_name)
        table_names = {t.name for t in snapshot.tables}
        assert table_names == {"customers", "orders"}

        assert len(snapshot.foreign_keys) == 1
        fk = snapshot.foreign_keys[0]
        assert fk.from_table == "orders"
        assert fk.from_column == "customer_id"
        assert fk.to_table == "customers"

        unused_names = {idx.index_name for idx in snapshot.unused_indexes}
        assert "idx_orders_status" in unused_names

        report = run_safe_explain(
            TEST_DSN,
            f"SELECT o.id FROM {schema_name}.orders o JOIN {schema_name}.customers c ON c.id = o.customer_id",
            analyze=True,
        )
        assert report.node_count >= 2
        assert report.execution_time_ms is not None
    finally:
        with psycopg.connect(TEST_DSN) as conn:
            with conn.cursor() as cur:
                cur.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")
                conn.commit()
