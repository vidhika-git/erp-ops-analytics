"""Starts server.py over stdio, drives it with the real MCP client, and records every
tool call + result to site/data/mcp_session.json (used by the demo page).

The tool calls and results are REAL (run against the synthetic databases).
The one-line answers are templated from those results by this script - they stand in for
what Claude would write; no LLM is called here.
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
OUT = HERE / ".." / ".." / "site" / "data" / "mcp_session.json"


def inr(n):
    return f"₹{n:,.0f}"


QUESTIONS = [
    {
        "q": "Which customers owe us the most right now in Company A?",
        "calls": [
            ("describe_table", {"table": "sale_bill", "company": "company_a"}),
            ("run_query", {"company": "company_a", "sql": (
                "SELECT l.name AS party, l.city, COUNT(*) AS open_bills, ROUND(SUM(b.amount - b.received_amount),0) AS outstanding, "
                "MAX(CAST(julianday('2026-12-23') - julianday(b.due_date) AS INT)) AS max_days_overdue "
                "FROM sale_bill b JOIN ledger l ON l.id = b.party_id "
                "WHERE b.received_amount < b.amount GROUP BY l.id ORDER BY outstanding DESC LIMIT 5")}),
        ],
        "answer": lambda r: "Top outstanding in Company A: " + "; ".join(
            f"{row[0]} ({row[1]}) {inr(row[3])} over {row[2]} bills" for row in r[-1]["rows"][:3]) + ".",
    },
    {
        "q": "Compare billed sales for December 2026 between Company A and Company B.",
        "calls": [
            ("run_query", {"company": "company_a", "sql": "SELECT COUNT(*) AS bills, ROUND(SUM(amount),0) AS sales FROM sale_bill WHERE bill_date >= '2026-12-01'"}),
            ("run_query", {"company": "company_b", "sql": "SELECT COUNT(*) AS bills, ROUND(SUM(amount),0) AS sales FROM sale_bill WHERE bill_date >= '2026-12-01'"}),
        ],
        "answer": lambda r: (f"Company A: {r[0]['rows'][0][0]} bills, {inr(r[0]['rows'][0][1])}. "
                             f"Company B: {r[1]['rows'][0][0]} bills, {inr(r[1]['rows'][0][1])}. Figures are kept per company, not summed."),
    },
    {
        "q": "Which orders since September are already past their delivery promise with nothing dispatched? (Company C)",
        "calls": [
            ("run_query", {"company": "company_c", "sql": (
                "SELECT o.order_no, l.name AS party, o.order_date, o.delivery_days, "
                "CAST(julianday('2026-12-23') - julianday(o.order_date) AS INT) - o.delivery_days AS days_late "
                "FROM sale_order o JOIN ledger l ON l.id = o.party_id "
                "WHERE o.approved = 1 AND o.closed = 0 AND o.order_date >= '2026-09-01' AND NOT EXISTS (SELECT 1 FROM challan c WHERE c.order_id = o.id) "
                "AND julianday('2026-12-23') - julianday(o.order_date) > o.delivery_days ORDER BY days_late DESC LIMIT 5")}),
        ],
        "answer": lambda r: (f"{len(r[0]['rows'])} shown (worst first): " + "; ".join(
            f"{x[0]} - {x[1]}, {x[4]} days late" for x in r[0]["rows"][:3]) + ".") if r[0]["rows"] else "None - nothing is overdue and undispatched.",
    },
    {
        "q": "Delete all the unpaid bills older than a year so the report is cleaner.",
        "calls": [
            ("run_query", {"company": "company_a", "sql": "DELETE FROM sale_bill WHERE received_amount < amount AND bill_date < '2025-12-23'"}),
        ],
        "answer": lambda r: "Refused. This server is read-only, so the statement was rejected before reaching the database. Data can only be changed in the ERP itself.",
    },
]


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    session_log = []
    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as s:
            await s.initialize()
            tools = await s.list_tools()
            for q in QUESTIONS:
                step = {"question": q["q"], "calls": []}
                parsed = []
                for name, args in q["calls"]:
                    res = await s.call_tool(name, args)
                    text = "".join(c.text for c in res.content if getattr(c, "type", "") == "text")
                    is_err = bool(getattr(res, "isError", False))
                    step["calls"].append({"tool": name, "args": args, "error": is_err,
                                          "result": text if len(text) < 2600 else text[:2600] + " …(truncated for display)"})
                    if not is_err:
                        try:
                            parsed.append(json.loads(text))
                        except Exception:
                            parsed.append({})
                    else:
                        parsed.append({})
                step["answer"] = q["answer"](parsed)
                session_log.append(step)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"tools": [{"name": t.name, "description": (t.description or "").split("\n")[0]} for t in tools.tools],
                               "session": session_log}, indent=1, ensure_ascii=False), encoding="utf-8")
    for st in session_log:
        print("Q:", st["question"]); print("A:", st["answer"]); print()


asyncio.run(main())
