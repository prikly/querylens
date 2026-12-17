# QueryLens

**PostgreSQL query execution plan analyzer, schema/index inspector, index advisor, and SQL migration safety linter** built with Python, FastAPI, PostgreSQL, and React.

## Architecture

```mermaid
flowchart LR
  UI["React Studio UI (frontend/)"] -->|REST API| API["FastAPI Control Plane"]
  SQL["SQL Migration / Read-Only Query"] --> CLI["querylens CLI (PR Check)"]
  API --> Linter["DDL/DML Lock Safety Linter"]
  API --> Introspect["pg_catalog Inspector & Safe EXPLAIN Runner"]
  Introspect --> PG[(PostgreSQL 16 + Demo Workload)]
  Introspect --> Plan["Plan Tree Analyzer & Index Advisor"]
```

## Features

- **SQL Migration Safety Linter (`src/querylens/linter.py`):** Rules `QL001`–`QL005` catching non-concurrent index builds, destructive DDL, unsafe `NOT NULL` additions, and unbounded `DELETE`/`UPDATE`.
- **Live PostgreSQL Introspection & Safe EXPLAIN (`src/querylens/introspect.py`):** Queries `pg_catalog` & `pg_stat_user_indexes` for table sizes, unused indexes, foreign-key graphs, and executes read-only `EXPLAIN` inside `statement_timeout` guardrails.
- **Index Advisor, PR Reporter & CLI (`src/querylens/advisor.py`, `cli.py`):** Recommends `CREATE INDEX CONCURRENTLY` DDL from `Seq Scan` filter predicates and formats Markdown PR comments (`querylens check` / `advise`).
- **QueryLens Studio (`frontend/`):** React + TypeScript UI served directly by FastAPI (when built) with Migration Linter, recursive `EXPLAIN` tree & Index Advisor, and Live Schema Inspector tabs.
- **Seeded E-Commerce Demo & Docker (`scripts/seed_demo.sql`, `docker-compose.yml`):** 2,500+ demo rows with intentional unused indexes and unindexed filter queries for instant exploration.

## Verification

- `13/13` `pytest` tests (unit, CLI, live PostgreSQL 16 introspection, and end-to-end seeded demo suite) + React/Vite build verified in GitHub Actions CI.

## Quick Start

```bash
# Run with Docker Compose (seeded Postgres 16 + FastAPI + Studio UI)
docker compose up --build   # http://127.0.0.1:8000

# Or run locally
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
npm --prefix frontend install && npm --prefix frontend run build
pytest -v
uvicorn querylens.app:app --reload
```
