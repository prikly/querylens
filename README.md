# QueryLens

**PostgreSQL query execution plan analyzer, schema/index inspector, index advisor, and SQL migration safety linter** built with Python, FastAPI, and PostgreSQL.

## Architecture

```mermaid
flowchart LR
  SQL["SQL Migration / Read-Only Query"] --> CLI["querylens CLI (PR Check)"]
  SQL --> API["FastAPI Control Plane"]
  API --> Linter["DDL/DML Lock Safety Linter"]
  API --> Introspect["pg_catalog Inspector & Safe EXPLAIN Runner"]
  Introspect --> PG[(PostgreSQL 16)]
  Introspect --> Plan["Plan Tree Analyzer & Index Advisor"]
```

## Implemented (Milestones 1–3)

- **SQL Migration Safety Linter (`src/querylens/linter.py`):** Static rules (`QL001`–`QL005`) catching non-concurrent index builds, destructive DDL, unsafe `NOT NULL` additions, and unbounded `DELETE`/`UPDATE`.
- **Live PostgreSQL Introspection (`src/querylens/introspect.py`):** Queries `pg_catalog` & `pg_stat_user_indexes` for table sizes, scan metrics, unused non-unique indexes, and foreign-key dependency graphs, plus a read-only `EXPLAIN` runner.
- **Index Advisor & PR Reporter (`src/querylens/advisor.py`):** Suggests `CREATE INDEX CONCURRENTLY` DDL from `Seq Scan` filter predicates and formats Markdown PR reports.
- **CLI & FastAPI Endpoints (`src/querylens/cli.py`, `app.py`):** `querylens check` / `querylens advise` CLI plus `/api/v1/lint`, `/api/v1/analyze-plan`, `/api/v1/introspect`, `/api/v1/explain`, and `/api/v1/advise`.
- **Automated Verification:** `pytest` unit, CLI, and live PostgreSQL 16 integration tests in GitHub Actions CI.

## Upcoming Milestones

- **M4:** Interactive React + TypeScript ER diagram & execution-plan heatmap UI
- **M5:** Seeded demo Postgres workload & Docker Compose stack

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
querylens check migrations/*.sql --format markdown
```
