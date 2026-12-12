# QueryLens

**PostgreSQL query execution plan analyzer, schema/index inspector, and SQL migration safety linter** built with Python, FastAPI, and PostgreSQL.

## Architecture

```mermaid
flowchart LR
  SQL["SQL Migration / Read-Only Query"] --> API["FastAPI Control Plane"]
  API --> Linter["DDL/DML Lock Safety Linter"]
  API --> Introspect["pg_catalog Inspector & Safe EXPLAIN Runner"]
  Introspect --> PG[(PostgreSQL 16)]
  Introspect --> Plan["Recursive Plan Tree Analyzer"]
```

## Implemented (Milestones 1–2)

- **SQL Migration Safety Linter (`src/querylens/linter.py`):** Static rules (`QL001`–`QL005`) catching non-concurrent index builds, destructive DDL, unsafe `NOT NULL` additions, and unbounded `DELETE`/`UPDATE`.
- **Live PostgreSQL Introspection (`src/querylens/introspect.py`):** Queries `pg_catalog` & `pg_stat_user_indexes` for table sizes, scan metrics, unused non-unique indexes, and foreign-key dependency graphs.
- **Read-Only Safe EXPLAIN Runner (`run_safe_explain`):** Rejects non-`SELECT` or multi-statement queries, executes inside `SET TRANSACTION READ ONLY` with `statement_timeout`, and scores the plan tree.
- **FastAPI Endpoints (`src/querylens/app.py`):** `/health`, `POST /api/v1/lint`, `POST /api/v1/analyze-plan`, `POST /api/v1/introspect`, and `POST /api/v1/explain`.
- **Automated Verification:** `pytest` unit + live PostgreSQL 16 integration tests in GitHub Actions CI.

## Upcoming Milestones

- **M3:** Index advisor + CLI (`querylens check`) for GitHub PR workflows
- **M4:** Interactive React + TypeScript ER diagram & execution-plan heatmap UI
- **M5:** Seeded demo Postgres workload & Docker Compose stack

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```
