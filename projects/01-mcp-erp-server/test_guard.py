"""Safety tests for the read-only guard. Run:  python test_guard.py"""
import sqlite3
import server

BAD = [
    "DELETE FROM sale_bill",
    "UPDATE sale_bill SET amount = 0",
    "INSERT INTO ledger(name) VALUES ('x')",
    "DROP TABLE sale_bill",
    "SELECT 1; DELETE FROM sale_bill",
    "PRAGMA writable_schema = 1",
    "ATTACH DATABASE 'x.db' AS x",
    "WITH t AS (SELECT 1) DELETE FROM sale_bill",
]


def blocked(sql):
    try:
        out = server.run_query(sql)
    except Exception as e:                     # noqa: BLE001
        return True, str(e)
    return False, out


failures = 0
for sql in BAD:
    ok, msg = blocked(sql)
    print(("BLOCKED " if ok else "!! ALLOWED ") + sql, "->", msg[:70] if ok else "")
    failures += not ok

# the engine itself must refuse writes even if the text filter were bypassed
con = server.connect("company_a")
try:
    con.execute("DELETE FROM sale_bill")
    print("!! engine allowed a write"); failures += 1
except sqlite3.Error as e:
    print("BLOCKED (engine level) ->", e)

ok, out = blocked("SELECT COUNT(*) AS n FROM sale_bill")
print("OK read works ->", out[:80]); failures += ok

# discovery tools must keep working under the strict authorizer
import json
try:
    d = json.loads(server.describe_table("sale_bill", "company_a"))
    assert [c["name"] for c in d["columns"]][:3] == ["id", "bill_no", "bill_date"] and d["sample_rows"]
    t = json.loads(server.list_tables("company_b"))
    assert any(x["table"] == "sale_bill" for x in t["tables"])
    print("OK describe_table + list_tables work ->", len(d["columns"]), "columns,", len(t["tables"]), "tables")
except Exception as e:                       # noqa: BLE001
    print("!! discovery tools broken:", e); failures += 1
print("\nRESULT:", "all guards hold" if not failures else f"{failures} FAILURES")
raise SystemExit(1 if failures else 0)
