#!/usr/bin/env python3
"""Read-only MCP server that lets Claude query a multi-company ERP database.

Demo build: SQLite files stand in for the SQL Server company databases.
The production shape is the same (swap `connect()` for pyodbc + a read-only login).

Run (stdio):   python server.py
Env:           ERP_DATA_DIR  directory holding company_*.db  (default ../../data)
"""
import json
import os
import re
import sqlite3
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DATA_DIR = Path(os.environ.get("ERP_DATA_DIR", Path(__file__).resolve().parent / ".." / ".." / "data")).resolve()
COMPANIES = {
    "company_a": "Company A (demo wholesale) - DEFAULT",
    "company_b": "Company B (demo Mumbai branch)",
    "company_c": "Company C (demo roots label)",
}
DEFAULT = "company_a"
MAX_ROWS = 500

mcp = FastMCP(
    "erp-readonly",
    instructions=(
        "Read-only access to the company ERP. Databases: company_a (DEFAULT), company_b = Mumbai branch, "
        "company_c = roots label. Every tool takes an optional `company`. When the user names a company, pass it "
        "on EVERY call for that question and say which company the figures come from. "
        "Use list_tables / describe_table before querying. Data cannot be changed from here."
    ),
)


# --------------------------------------------------------------------------- safety
_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def _authorizer(action, arg1=None, *_):
    """Engine-level guard: anything that is not a plain read is denied by SQLite itself.
    The only PRAGMA permitted is the read-only table_info used by describe_table."""
    if action == sqlite3.SQLITE_PRAGMA:
        return sqlite3.SQLITE_OK if (arg1 or "").lower() == "table_info" else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def connect(company: str) -> sqlite3.Connection:
    company = (company or DEFAULT).strip().lower()
    if company not in COMPANIES:
        raise ValueError(f"Unknown company '{company}'. Choose one of: {', '.join(COMPANIES)}")
    path = DATA_DIR / f"{company}.db"
    # layer 1: file opened read-only; layer 2: query_only pragma; layer 3: authorizer; layer 4: statement filter
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON")
    con.set_authorizer(_authorizer)
    con.row_factory = sqlite3.Row
    return con


_SINGLE_SELECT = re.compile(r"^\s*(with|select)\b", re.I)


def check_sql(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("Only one statement per call is allowed.")
    if not _SINGLE_SELECT.match(s):
        raise ValueError("Read-only server: only SELECT / WITH queries are allowed.")
    return s


# --------------------------------------------------------------------------- tools
@mcp.tool()
def list_companies() -> str:
    """List the company databases this server can read."""
    return json.dumps([{"company": k, "description": v, "default": k == DEFAULT} for k, v in COMPANIES.items()], indent=2)


@mcp.tool()
def list_tables(company: str = "") -> str:
    """List tables and views in a company database (empty company = default)."""
    with connect(company) as con:
        rows = con.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name").fetchall()
        out = []
        for r in rows:
            n = con.execute(f'SELECT COUNT(*) FROM "{r["name"]}"').fetchone()[0]
            out.append({"table": r["name"], "type": r["type"], "rows": n})
    return json.dumps({"company": company or DEFAULT, "tables": out}, indent=2)


@mcp.tool()
def describe_table(table: str, company: str = "") -> str:
    """Columns and types of one table. Use before writing a query."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", table):
        raise ValueError("Invalid table name.")
    with connect(company) as con:
        cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()      # the one PRAGMA the authorizer allows
        if not cols:
            raise ValueError(f"No such table: {table}")
        sample = con.execute(f'SELECT * FROM "{table}" LIMIT 2').fetchall()
    return json.dumps({
        "company": company or DEFAULT, "table": table,
        "columns": [{"name": c["name"], "type": c["type"], "pk": bool(c["pk"])} for c in cols],
        "sample_rows": [dict(r) for r in sample],
    }, indent=2, default=str)


@mcp.tool()
def run_query(sql: str, company: str = "", max_rows: int = 200) -> str:
    """Run ONE read-only SELECT. Rows are capped (max 500). Returns JSON with columns, rows, truncated flag."""
    sql = check_sql(sql)
    cap = max(1, min(int(max_rows), MAX_ROWS))
    with connect(company) as con:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(cap + 1)
    truncated = len(rows) > cap
    return json.dumps({
        "company": company or DEFAULT, "columns": cols,
        "rows": [list(r) for r in rows[:cap]], "row_count": min(len(rows), cap), "truncated": truncated,
    }, default=str)


if __name__ == "__main__":
    mcp.run()
