# QueryLens

**PostgreSQL query execution plan analyzer, schema/index inspector, and SQL migration safety linter** built with Python, FastAPI, and PostgreSQL.

## Architecture

```mermaid
flowchart LR
  SQL["SQL Migration / EXPLAIN JSON"] --> API["FastAPI Control Plane"]
  API --> Linter["DDL/DML Lock Safety Linter"]
  API --> Plan["Recursive Plan Tree Analyzer"]
  Linter --> Report["Severity Findings (QL001-QL005)"]
  Plan --> Report2["Bottleneck Diagnostics (QP001-QP003)"]
```

## Implemented (Milestone 1)

- **SQL Migration Safety Linter (`src/querylens/linter.py`):** Static rules (`QL001`–`QL005`) catching non-concurrent index builds, destructive DDL (`DROP TABLE`/`TRUNCATE`), unsafe `NOT NULL` additions without defaults, and unbounded `DELETE`/`UPDATE` statements.
- **Recursive Query Plan Analyzer (`src/querylens/plan_analyzer.py`):** Walks `EXPLAIN (ANALYZE, FORMAT JSON)` trees to detect large sequential scans, high filter-discard ratios, and disk-spilling sorts.
- **FastAPI Endpoints (`src/querylens/app.py`):** `/health`, `POST /api/v1/lint`, and `POST /api/v1/analyze-plan`.
- **Automated Verification:** `pytest` unit + API suite and GitHub Actions CI.

## Upcoming Milestones

- **M2:** Live PostgreSQL `pg_catalog` & unused index introspection with read-only `EXPLAIN` runner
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
