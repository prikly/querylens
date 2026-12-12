from querylens.linter import Severity, lint_migration_sql


def test_detects_non_concurrent_create_index() -> None:
    sql = "CREATE INDEX idx_orders_user_id ON orders (user_id);"
    findings = lint_migration_sql(sql)
    assert len(findings) == 1
    assert findings[0].rule_id == "QL001"
    assert findings[0].severity == Severity.ERROR


def test_allows_concurrent_create_index() -> None:
    sql = "CREATE INDEX CONCURRENTLY idx_orders_user_id ON orders (user_id);"
    assert lint_migration_sql(sql) == []


def test_detects_unsafe_not_null_and_unbounded_delete() -> None:
    sql = """
    -- Unsafe migration
    ALTER TABLE accounts ADD COLUMN plan_tier TEXT NOT NULL;
    DELETE FROM audit_logs;
    """
    findings = lint_migration_sql(sql)
    rule_ids = {f.rule_id for f in findings}
    assert rule_ids == {"QL003", "QL004"}
