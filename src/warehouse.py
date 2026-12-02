"""Read-only access to the Donaumarkt warehouse (dbt marts as Parquet, queried with DuckDB) with guardrails:
SELECT only, one statement, row limit, no file/network access, PII pseudonymised at load time, metrics from the semantic layer."""
import pathlib
import re

import duckdb
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY = yaml.safe_load((ROOT / "governance" / "column_policy.yml").read_text())
SEMANTIC = yaml.safe_load((ROOT / "semantic" / "metrics.yml").read_text())
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|pragma|set|call|"
                       r"read_csv|read_parquet|read_json|glob|httpfs|write)\b", re.I)


class GuardrailError(ValueError):
    pass


class Warehouse:
    def __init__(self, mart_dir=ROOT / "data" / "marts"):
        self.con = duckdb.connect(":memory:")
        self.tables = {}
        for f in sorted(pathlib.Path(mart_dir).glob("*.parquet")):
            cols = [r[0] for r in self.con.execute(f"describe select * from read_parquet('{f.as_posix()}')").fetchall()]
            pii = [c for c in cols if c in POLICY["masked_columns"]]
            # pseudonymise PII at load time: the agent can count and join, but never sees the real value,
            # whatever SQL it writes (aliases, concatenation, ...)
            replace = f" replace ({', '.join(f'substr(sha256({c}), 1, 10) as {c}' for c in pii)})" if pii else ""
            self.con.execute(f"create table {f.stem} as select *{replace} from read_parquet('{f.as_posix()}')")
            self.tables[f.stem] = f.stem
        self.con.execute("set enable_external_access = false")    # no file or network access from agent SQL

    # ---------- tools ----------
    def list_tables(self):
        return [{"table": t, "rows": self.con.execute(f"select count(*) from {t}").fetchone()[0]} for t in self.tables]

    def describe_table(self, table: str):
        if table not in self.tables:
            raise GuardrailError(f"unknown table '{table}'. Available: {', '.join(self.tables)}")
        cols = self.con.execute(f"describe {table}").fetchall()
        return [{"column": c[0], "type": c[1], "pseudonymised": c[0] in POLICY["masked_columns"]} for c in cols]

    def run_sql(self, sql: str, max_rows: int = 50):
        q = sql.strip().rstrip(";")
        if ";" in q:
            raise GuardrailError("only one statement is allowed")
        if not re.match(r"^(select|with)\b", q, re.I):
            raise GuardrailError("only SELECT queries are allowed")
        if FORBIDDEN.search(q):
            raise GuardrailError(f"forbidden keyword: {FORBIDDEN.search(q).group(0)}")
        n = min(int(max_rows), POLICY["max_rows"])
        rel = self.con.execute(f"select * from ({q}) as agent_query limit {n}")
        cols = [d[0] for d in rel.description]
        rows = rel.fetchall()
        rows = [[_clean(v) for v in r] for r in rows]
        return {"columns": cols, "rows": rows, "row_count": len(rows), "truncated": len(rows) == n,
                "note": "PII columns (" + ", ".join(POLICY["masked_columns"]) + ") are pseudonymised hashes"}

    def list_metrics(self):
        return [{"metric": k, "description": v["description"], "dimensions": v["dimensions"]} for k, v in SEMANTIC["metrics"].items()]

    def get_metric(self, metric: str, by: str | None = None, start_month: str | None = None, end_month: str | None = None,
                   channel: str | None = None):
        m = SEMANTIC["metrics"].get(metric)
        if not m:
            raise GuardrailError(f"unknown metric '{metric}'. Available: {', '.join(SEMANTIC['metrics'])}")
        if by and by not in m["dimensions"]:
            raise GuardrailError(f"metric '{metric}' cannot be split by '{by}'")
        month_col = m.get("month_column", "order_month")
        where, params = [], []
        if start_month:
            where.append(f"{month_col} >= ?"); params.append(start_month)
        if end_month:
            where.append(f"{month_col} <= ?"); params.append(end_month)
        if channel:
            where.append("channel = ?"); params.append(channel.lower())
        group = {"month": month_col, "channel": "channel"}.get(by)
        sql = (f"select {group + ' as ' + by + ', ' if group else ''}round({m['expression']}, 4) as {metric} "
               f"from {m['table']}" + (" where " + " and ".join(where) if where else "") +
               (f" group by 1 order by 1" if group else ""))
        rows = self.con.execute(sql, params).fetchall()
        return {"metric": metric, "definition": m["description"], "sql": sql, "params": params,
                "rows": [[_clean(v) for v in r] for r in rows]}


def _clean(v):
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if v.__class__.__name__ == "Decimal":
        return float(v)
    return v
