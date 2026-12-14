import { useState } from "react";

interface LintFinding {
  rule_id: string;
  severity: "error" | "warning" | "info";
  statement_index: number;
  message: string;
  suggestion: string;
  snippet: string;
}

interface PlanNode {
  "Node Type": string;
  "Relation Name"?: string;
  "Total Cost"?: number;
  "Actual Rows"?: number;
  "Rows Removed by Filter"?: number;
  Filter?: string;
  Plans?: PlanNode[];
}

interface PlanIssue {
  code: string;
  severity: string;
  node_type: string;
  relation: string | null;
  detail: string;
  recommendation: string;
}

interface IndexRec {
  table: string;
  columns: string[];
  suggested_ddl: string;
  reason: string;
}

interface SchemaSnapshot {
  schema: string;
  tables: { name: string; estimated_rows: number; total_bytes: number; seq_scans: number; idx_scans: number }[];
  unused_indexes: { table_name: string; index_name: string; size_bytes: number }[];
  foreign_keys: { constraint_name: string; from_table: string; from_column: string; to_table: string; to_column: string }[];
}

const SAMPLE_SQL = `CREATE INDEX idx_orders_status ON orders (status);
ALTER TABLE accounts ADD COLUMN plan_tier TEXT NOT NULL;
DELETE FROM audit_logs;`;

const SAMPLE_PLAN = JSON.stringify(
  [
    {
      "Execution Time": 142.6,
      Plan: {
        "Node Type": "Sort",
        "Total Cost": 4820.5,
        "Sort Space Type": "Disk",
        "Sort Space Used": 12400,
        Plans: [
          {
            "Node Type": "Seq Scan",
            "Relation Name": "events",
            "Actual Rows": 2500,
            "Rows Removed by Filter": 25000,
            Filter: "(status = 'failed'::text)",
            "Total Cost": 3100.0,
          },
        ],
      },
    },
  ],
  null,
  2
);

const API_BASE = import.meta.env.VITE_API_URL ?? "";

function PlanTreeNode({ node }: { node: PlanNode }) {
  const isSeq = node["Node Type"] === "Seq Scan";
  return (
    <div className="plan-node">
      <div>
        <strong style={{ color: isSeq ? "var(--amber)" : "var(--text)" }}>{node["Node Type"]}</strong>
        {node["Relation Name"] && <span className="mono muted"> on {node["Relation Name"]}</span>}
        {node["Total Cost"] !== undefined && (
          <span className="mono muted"> · cost {node["Total Cost"]}</span>
        )}
      </div>
      {node.Filter && <div className="mono muted">Filter: {node.Filter}</div>}
      {(node.Plans ?? []).map((child, idx) => (
        <PlanTreeNode key={idx} node={child} />
      ))}
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState<"lint" | "plan" | "schema">("lint");

  const [sql, setSql] = useState(SAMPLE_SQL);
  const [lintResult, setLintResult] = useState<{ safe: boolean; findings: LintFinding[] } | null>(null);

  const [planText, setPlanText] = useState(SAMPLE_PLAN);
  const [planReport, setPlanReport] = useState<{
    total_cost: number;
    execution_time_ms: number | null;
    issues: PlanIssue[];
  } | null>(null);
  const [recs, setRecs] = useState<IndexRec[]>([]);
  const [parsedRoot, setParsedRoot] = useState<PlanNode | null>(null);

  const [dsn, setDsn] = useState("postgresql://localhost:5432/postgres");
  const [schemaName, setSchemaName] = useState("public");
  const [snapshot, setSnapshot] = useState<SchemaSnapshot | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  async function runLint() {
    setErrorMsg("");
    const res = await fetch(`${API_BASE}/api/v1/lint`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql }),
    });
    const body = await res.json();
    if (!res.ok) setErrorMsg(body.detail ?? "Lint failed");
    else setLintResult(body);
  }

  async function runPlanAnalysis() {
    setErrorMsg("");
    try {
      const explain_json = JSON.parse(planText);
      const root = Array.isArray(explain_json) ? explain_json[0]?.Plan : explain_json?.Plan;
      setParsedRoot(root ?? null);

      const [aRes, rRes] = await Promise.all([
        fetch(`${API_BASE}/api/v1/analyze-plan`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ explain_json }),
        }),
        fetch(`${API_BASE}/api/v1/advise`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ explain_json }),
        }),
      ]);
      if (aRes.ok) setPlanReport(await aRes.json());
      if (rRes.ok) {
        const recBody = (await rRes.json()) as { recommendations: IndexRec[] };
        setRecs(recBody.recommendations);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Invalid EXPLAIN JSON");
    }
  }

  async function runIntrospect() {
    setErrorMsg("");
    const res = await fetch(`${API_BASE}/api/v1/introspect`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dsn, schema_name: schemaName }),
    });
    const body = await res.json();
    if (!res.ok) setErrorMsg(body.detail ?? "Introspection failed");
    else setSnapshot(body as SchemaSnapshot);
  }

  return (
    <div className="wrap">
      <header className="head">
        <div>
          <h1>QueryLens Studio</h1>
          <p>PostgreSQL migration lock linter, EXPLAIN plan heatmap &amp; schema graph inspector</p>
        </div>
        {errorMsg && <span className="badge error">{errorMsg}</span>}
      </header>

      <div className="tabs">
        <button type="button" className={`tab ${tab === "lint" ? "active" : ""}`} onClick={() => setTab("lint")}>
          1. Migration Linter
        </button>
        <button type="button" className={`tab ${tab === "plan" ? "active" : ""}`} onClick={() => setTab("plan")}>
          2. EXPLAIN Tree &amp; Index Advisor
        </button>
        <button type="button" className={`tab ${tab === "schema" ? "active" : ""}`} onClick={() => setTab("schema")}>
          3. Live Schema &amp; FK Inspector
        </button>
      </div>

      {tab === "lint" && (
        <section className="split">
          <div className="card">
            <h2>SQL Migration Input</h2>
            <textarea rows={12} value={sql} onChange={(e) => setSql(e.target.value)} />
            <div className="actions">
              <button type="button" className="primary" onClick={runLint}>Run Safety Check</button>
              <button type="button" className="ghost" onClick={() => setSql(SAMPLE_SQL)}>Load Sample</button>
            </div>
          </div>
          <div className="card">
            <h2>
              Findings{" "}
              {lintResult && (
                <span className={`badge ${lintResult.safe ? "ok" : "error"}`}>
                  {lintResult.safe ? "SAFE" : "BLOCKED"}
                </span>
              )}
            </h2>
            {!lintResult && <p className="muted">Run safety check to detect lock hazards and destructive DDL.</p>}
            {lintResult?.findings.map((f, i) => (
              <div key={i} className="finding">
                <div>
                  <span className={`badge ${f.severity === "error" ? "error" : "warning"}`}>{f.rule_id}</span>{" "}
                  <strong>{f.message}</strong>
                </div>
                <div className="muted" style={{ marginTop: 4 }}>Fix: {f.suggestion}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {tab === "plan" && (
        <section className="split">
          <div className="card">
            <h2>EXPLAIN (ANALYZE, FORMAT JSON)</h2>
            <textarea rows={14} value={planText} onChange={(e) => setPlanText(e.target.value)} />
            <div className="actions">
              <button type="button" className="primary" onClick={runPlanAnalysis}>Analyze &amp; Advise</button>
            </div>
          </div>
          <div className="card">
            <h2>Execution Tree &amp; Index Recommendations</h2>
            {parsedRoot && <PlanTreeNode node={parsedRoot} />}
            {planReport?.issues.map((issue, idx) => (
              <div key={idx} className="finding" style={{ marginTop: 10 }}>
                <span className="badge warning">{issue.code}</span> <strong>{issue.detail}</strong>
                <div className="muted">{issue.recommendation}</div>
              </div>
            ))}
            {recs.map((rec, idx) => (
              <div key={idx} className="finding" style={{ borderColor: "var(--green)" }}>
                <span className="badge ok">INDEX ADVISOR</span>
                <div className="mono" style={{ marginTop: 6, color: "var(--green)" }}>{rec.suggested_ddl}</div>
                <div className="muted" style={{ marginTop: 4 }}>{rec.reason}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {tab === "schema" && (
        <section className="split">
          <div className="card">
            <h2>PostgreSQL Connection</h2>
            <input value={dsn} onChange={(e) => setDsn(e.target.value)} placeholder="PostgreSQL DSN" />
            <input
              value={schemaName}
              onChange={(e) => setSchemaName(e.target.value)}
              placeholder="Schema (e.g. public)"
              style={{ marginTop: 10 }}
            />
            <div className="actions">
              <button type="button" className="primary" onClick={runIntrospect}>Introspect Schema</button>
            </div>
          </div>
          <div className="card">
            <h2>Tables, Unused Indexes &amp; Foreign Keys</h2>
            {!snapshot && <p className="muted">Connect to inspect pg_catalog tables, unused indexes, and FK edges.</p>}
            {snapshot && (
              <div>
                <p className="mono">
                  Tables: {snapshot.tables.length} · Unused Indexes: {snapshot.unused_indexes.length} · FK Edges:{" "}
                  {snapshot.foreign_keys.length}
                </p>
                {snapshot.foreign_keys.map((fk) => (
                  <div key={fk.constraint_name} className="finding" style={{ marginTop: 8 }}>
                    <span className="mono">
                      {fk.from_table}.{fk.from_column} → {fk.to_table}.{fk.to_column}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
