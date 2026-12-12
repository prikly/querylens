from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class LintFinding:
    rule_id: str
    severity: Severity
    statement_index: int
    message: str
    suggestion: str
    snippet: str


_COMMENT_LINE_RE = re.compile(r"--[^\n]*")
_COMMENT_BLOCK_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def strip_sql_comments(sql: str) -> str:
    """Removes line and block SQL comments while preserving statement delimiters."""
    without_blocks = _COMMENT_BLOCK_RE.sub(" ", sql)
    return _COMMENT_LINE_RE.sub(" ", without_blocks)


def split_statements(sql: str) -> list[str]:
    """Splits SQL text into normalized non-empty statements."""
    cleaned = strip_sql_comments(sql)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def lint_migration_sql(sql: str) -> list[LintFinding]:
    """
    Analyzes DDL/DML migration statements for PostgreSQL lock hazards and destructive patterns.
    """
    findings: list[LintFinding] = []
    statements = split_statements(sql)

    for idx, stmt in enumerate(statements, start=1):
        normalized = " ".join(stmt.split())
        upper = normalized.upper()
        snippet = normalized[:120] + ("..." if len(normalized) > 120 else "")

        # QL001: CREATE INDEX without CONCURRENTLY acquires SHARE lock blocking writes
        if re.search(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b", upper) and "CONCURRENTLY" not in upper:
            findings.append(
                LintFinding(
                    rule_id="QL001",
                    severity=Severity.ERROR,
                    statement_index=idx,
                    message="CREATE INDEX without CONCURRENTLY blocks writes on the target table.",
                    suggestion="Use CREATE INDEX CONCURRENTLY (outside a transaction block).",
                    snippet=snippet,
                )
            )

        # QL002: Destructive DROP TABLE or TRUNCATE
        if re.search(r"\b(?:DROP\s+TABLE|TRUNCATE(?:\s+TABLE)?)\b", upper):
            findings.append(
                LintFinding(
                    rule_id="QL002",
                    severity=Severity.ERROR,
                    statement_index=idx,
                    message="Destructive table removal or truncation detected.",
                    suggestion="Guard with backups, deprecate column/table in two phases, or require explicit sign-off.",
                    snippet=snippet,
                )
            )

        # QL003: ALTER TABLE ... ADD COLUMN ... NOT NULL without DEFAULT
        if (
            "ALTER TABLE" in upper
            and "ADD COLUMN" in upper
            and "NOT NULL" in upper
            and "DEFAULT" not in upper
        ):
            findings.append(
                LintFinding(
                    rule_id="QL003",
                    severity=Severity.ERROR,
                    statement_index=idx,
                    message="Adding a NOT NULL column without a DEFAULT fails on non-empty tables.",
                    suggestion="Add the column as nullable, backfill in batches, then apply NOT VALID / VALIDATE CONSTRAINT.",
                    snippet=snippet,
                )
            )

        # QL004: Unbounded DELETE or UPDATE without WHERE
        if re.match(r"^(?:DELETE\s+FROM|UPDATE)\b", upper) and not re.search(r"\bWHERE\b", upper):
            findings.append(
                LintFinding(
                    rule_id="QL004",
                    severity=Severity.WARNING,
                    statement_index=idx,
                    message="DML statement has no WHERE clause and will mutate every row.",
                    suggestion="Scope the mutation with an explicit WHERE predicate or batched key range.",
                    snippet=snippet,
                )
            )

        # QL005: DROP INDEX without CONCURRENTLY / IF EXISTS
        if re.search(r"\bDROP\s+INDEX\b", upper) and "CONCURRENTLY" not in upper:
            findings.append(
                LintFinding(
                    rule_id="QL005",
                    severity=Severity.WARNING,
                    statement_index=idx,
                    message="DROP INDEX without CONCURRENTLY takes an ACCESS EXCLUSIVE lock.",
                    suggestion="Prefer DROP INDEX CONCURRENTLY IF EXISTS to avoid blocking reads and writes.",
                    snippet=snippet,
                )
            )

    return findings
