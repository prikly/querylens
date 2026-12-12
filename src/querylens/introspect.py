from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any

import psycopg

from querylens.linter import strip_sql_comments
from querylens.plan_analyzer import PlanReport, analyze_explain_json


@dataclass(frozen=True)
class TableStat:
    name: str
    estimated_rows: int
    total_bytes: int
    seq_scans: int
    idx_scans: int


@dataclass(frozen=True)
class IndexStat:
    table_name: str
    index_name: str
    is_unique: bool
    is_primary: bool
    scans: int
    size_bytes: int
    definition: str


@dataclass(frozen=True)
class ForeignKeyEdge:
    constraint_name: str
    from_table: str
    from_column: str
    to_table: str
    to_column: str


@dataclass(frozen=True)
class SchemaSnapshot:
    schema: str
    tables: list[TableStat]
    indexes: list[IndexStat]
    unused_indexes: list[IndexStat]
    foreign_keys: list[ForeignKeyEdge]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "tables": [asdict(t) for t in self.tables],
            "indexes": [asdict(i) for i in self.indexes],
            "unused_indexes": [asdict(i) for i in self.unused_indexes],
            "foreign_keys": [asdict(fk) for fk in self.foreign_keys],
        }


_SAFE_SELECT_RE = re.compile(r"^\s*(?:WITH\b|SELECT\b)", re.IGNORECASE)
_FORBIDDEN_WRITE_RE = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY)\b",
    re.IGNORECASE,
)


def validate_readonly_query(query: str) -> str:
    """Validates that a query is a single read-only SELECT/CTE statement."""
    cleaned = strip_sql_comments(query).strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("Query must not be empty.")
    if ";" in cleaned:
        raise ValueError("Multi-statement queries are not permitted in safe EXPLAIN.")
    if not _SAFE_SELECT_RE.match(cleaned):
        raise ValueError("Only SELECT or WITH ... SELECT statements are permitted.")
    if _FORBIDDEN_WRITE_RE.search(cleaned):
        raise ValueError("Query contains non-read-only SQL keywords.")
    return cleaned


def introspect_schema(dsn: str, schema: str = "public") -> SchemaSnapshot:
    """Introspects PostgreSQL tables, index usage, unused indexes, and foreign-key edges."""
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                  c.relname AS table_name,
                  GREATEST(c.reltuples::bigint, 0) AS estimated_rows,
                  pg_total_relation_size(c.oid) AS total_bytes,
                  COALESCE(s.seq_scan, 0) AS seq_scans,
                  COALESCE(s.idx_scan, 0) AS idx_scans
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
                WHERE n.nspname = %s
                  AND c.relkind = 'r'
                ORDER BY total_bytes DESC, c.relname ASC
                """,
                (schema,),
            )
            tables = [
                TableStat(
                    name=row[0],
                    estimated_rows=int(row[1]),
                    total_bytes=int(row[2]),
                    seq_scans=int(row[3]),
                    idx_scans=int(row[4]),
                )
                for row in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT
                  t.relname AS table_name,
                  i.relname AS index_name,
                  ix.indisunique,
                  ix.indisprimary,
                  COALESCE(sui.idx_scan, 0) AS scans,
                  pg_relation_size(i.oid) AS size_bytes,
                  pg_get_indexdef(i.oid) AS definition
                FROM pg_index ix
                JOIN pg_class t ON t.oid = ix.indrelid
                JOIN pg_class i ON i.oid = ix.indexrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                LEFT JOIN pg_stat_user_indexes sui ON sui.indexrelid = i.oid
                WHERE n.nspname = %s
                ORDER BY t.relname ASC, i.relname ASC
                """,
                (schema,),
            )
            indexes = [
                IndexStat(
                    table_name=row[0],
                    index_name=row[1],
                    is_unique=bool(row[2]),
                    is_primary=bool(row[3]),
                    scans=int(row[4]),
                    size_bytes=int(row[5]),
                    definition=str(row[6]),
                )
                for row in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT
                  con.conname AS constraint_name,
                  src_tbl.relname AS from_table,
                  src_col.attname AS from_column,
                  dst_tbl.relname AS to_table,
                  dst_col.attname AS to_column
                FROM pg_constraint con
                JOIN pg_class src_tbl ON src_tbl.oid = con.conrelid
                JOIN pg_namespace n ON n.oid = src_tbl.relnamespace
                JOIN pg_class dst_tbl ON dst_tbl.oid = con.confrelid
                JOIN pg_attribute src_col
                  ON src_col.attrelid = con.conrelid AND src_col.attnum = con.conkey[1]
                JOIN pg_attribute dst_col
                  ON dst_col.attrelid = con.confrelid AND dst_col.attnum = con.confkey[1]
                WHERE con.contype = 'f'
                  AND n.nspname = %s
                ORDER BY src_tbl.relname ASC, con.conname ASC
                """,
                (schema,),
            )
            foreign_keys = [
                ForeignKeyEdge(
                    constraint_name=row[0],
                    from_table=row[1],
                    from_column=row[2],
                    to_table=row[3],
                    to_column=row[4],
                )
                for row in cur.fetchall()
            ]

    unused = [idx for idx in indexes if not idx.is_unique and not idx.is_primary and idx.scans == 0]
    return SchemaSnapshot(
        schema=schema,
        tables=tables,
        indexes=indexes,
        unused_indexes=unused,
        foreign_keys=foreign_keys,
    )


def run_safe_explain(
    dsn: str,
    query: str,
    analyze: bool = False,
    timeout_ms: int = 3000,
    seq_scan_row_threshold: int = 1000,
) -> PlanReport:
    """
    Executes EXPLAIN (FORMAT JSON) inside a read-only transaction with a bounded timeout.
    """
    safe_sql = validate_readonly_query(query)
    explain_opts = "ANALYZE, BUFFERS, FORMAT JSON" if analyze else "FORMAT JSON"

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
                cur.execute(f"EXPLAIN ({explain_opts}) {safe_sql}")
                row = cur.fetchone()
                if not row:
                    raise ValueError("PostgreSQL returned an empty EXPLAIN result.")
                payload = row[0]

    return analyze_explain_json(payload, seq_scan_row_threshold=seq_scan_row_threshold)
