# QueryLens

**PostgreSQL query execution plan analyzer, schema/index inspector, index advisor, and SQL migration safety linter** built with Python, FastAPI, PostgreSQL, and React.

## Architecture

```mermaid
flowchart LR
  UI["React Studio UI (frontend/)"] -->|REST API| API["FastAPI Control Plane"]
  SQL["SQL Migration / Read-Only Query"] --> CLI["querylens CLI (PR Check)"]
  API --> Linter["DDL/DML Lock Safety Linter"]
  API --> Introspect["pg_catalog Inspector & Safe EXPLAIN Runner"]
  Introspect --> PG[(PostgreSQL 16)]
  Introspect --> Plan["Plan Tree Analyzer & Index Advisor"]
```

## Implemented (Milestones 1–4)

- **SQL Migration Safety Linter (`src/querylens/linter.py`):** Rules `QL001`–`QL005` catching non-concurrent index builds, destructive DDL, unsafe `NOT NULL` additions, and unbounded `DELETE`/`UPDATE`.
- **Live PostgreSQL Introspection (`src/querylens/introspect.py`):** Queries `pg_catalog` & `pg_stat_user_indexes` for table sizes, scan metrics, unused non-unique indexes, and foreign-key dependency graphs, plus a read-only `EXPLAIN` runner.
- **Index Advisor & PR Reporter (`src/querylens/advisor.py`, `cli.py`):** Suggests `CREATE INDEX CONCURRENTLY` DDL from `Seq Scan` predicates and formats Markdown PR reports (`querylens check` / `advise`).
- **Interactive QueryLens Studio (`frontend/`):** React + TypeScript + Vite UI with Migration Linter playground, recursive `EXPLAIN` execution tree & Index Advisor view, and live PostgreSQL schema/FK inspector.
- **Automated Verification:** `pytest` unit/CLI/Postgres 16 integration tests and React/Vite build verification in GitHub Actions CI.

## Upcoming Milestone (M5)

- Seeded e-commerce Postgres sample dataset (`scripts/seed_demo.sql`) + Docker Compose stack.

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
npm --prefix frontend install && npm --prefix frontend run build
```
