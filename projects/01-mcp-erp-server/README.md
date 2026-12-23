# 1 · Claude MCP ERP integration

Read-only MCP server exposing a multi-company ERP to Claude. Tools: `list_companies`, `list_tables`, `describe_table`, `run_query`.

```powershell
pip install "mcp<2"
python test_guard.py        # 11 safety checks
python record_session.py    # drives the server with a real MCP client, writes site/data/mcp_session.json
```
Use from Claude Desktop / Claude Code by registering `python server.py` as a stdio MCP server (set `ERP_DATA_DIR` if the databases live elsewhere).

**Read-only is enforced four ways:** read-only file mode, `PRAGMA query_only`, a SQLite authorizer that denies anything but reads (the only PRAGMA allowed is `table_info`), and a one-statement `SELECT/WITH` filter with a 500-row cap. `WITH t AS (...) DELETE ...` slips past the text filter and is stopped by the engine; `test_guard.py` proves it.

**Found while building:** the first version of the authorizer also blocked `describe_table` (it uses a PRAGMA). The recorded-session screenshot showed the error, and `test_guard.py` now includes a discovery-tools check so that can't regress.

**Production note:** demo uses SQLite. For SQL Server, swap `connect()` for pyodbc with a login that only has `db_datareader`, and keep the statement filter + row cap.
