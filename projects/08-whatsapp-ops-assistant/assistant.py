#!/usr/bin/env python3
"""WhatsApp operations assistant: the data side of three use cases, on generated data.

Use case 1  Bill and payment messages
    New bills / bills nearing their due date are written as rows (the "sheet"); each new row triggers a
    WhatsApp template message to the client. Here: the rows and the rendered messages.
Use case 2  Team and supplier nudges
    Late sale orders (grouped per salesperson) and late purchase orders (grouped per supplier) become one
    short message each, instead of a manager chasing people one by one.
Use case 3  Owner assistant
    A morning digest plus question answering ("yesterday's sales", "who owes the most", "Shree Fashions kitna baaki hai").
    Rules first: every answer is computed from the database, never guessed. A question no rule covers is
    refused and logged as a gap for an admin to write a new rule.

Output: site/data/whatsapp.json (read by demos/08-whatsapp.html). Re-running rewrites the file.
Usage: python assistant.py
"""
import datetime as dt
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / ".." / ".." / "data"
OUT = HERE / ".." / ".." / "site" / "data" / "whatsapp.json"
TODAY = dt.date(2026, 12, 23)
COMPANIES = {"company_a": "Company A", "company_b": "Company B (Mumbai)", "company_c": "Company C (Roots)"}
STALE = 180   # open items older than this are reported as a count, not chased

TEMPLATES = {
    "bill_generated": "Hello {party}, your bill {bill_no} dated {bill_date} for \u20b9{amount} has been generated. Payment is due by {due}. Thank you for your business.",
    "reminder_5d": "Hello {party}, a gentle reminder: bill {bill_no} of \u20b9{amount} is due on {due} (in {days} days). Please arrange the payment.",
    "reminder_2d": "Hello {party}, bill {bill_no} of \u20b9{amount} falls due on {due}. Kindly release the payment to avoid delay.",
    "order_late": "Order {order_no} for {party} was promised by {due} and is not dispatched yet ({days} days late). Please update the status.",
    "po_late": "PO {po_no}: {pending} pcs still pending, due {due} ({days} days late). Please confirm your delivery date today.",
}


def q(con, sql, *a):
    cur = con.execute(sql, a)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def phone(i):
    return f"+91 98XXX XX{i % 100:02d}"      # masked and fake on purpose


def build(code):
    con = sqlite3.connect(f"file:{(DATA / (code + '.db')).resolve().as_posix()}?mode=ro", uri=True)
    t = TODAY.isoformat()
    yday = (TODAY - dt.timedelta(days=1)).isoformat()
    m_start = TODAY.replace(day=1).isoformat()
    d30 = (TODAY - dt.timedelta(days=30)).isoformat()
    d90 = (TODAY - dt.timedelta(days=90)).isoformat()

    # ---- money in and out -------------------------------------------------
    open_bills = q(con, "SELECT b.bill_no, b.bill_date, b.due_date, b.party_id, l.name AS party, l.collector, "
                        "ROUND(b.amount - b.received_amount) AS outstanding, ROUND(b.amount) AS amount, "
                        "CAST(julianday(b.due_date) - julianday(?) AS INT) AS days_to_due "
                        "FROM sale_bill b JOIN ledger l ON l.id = b.party_id WHERE b.received_amount < b.amount", t)
    outstanding = sum(r["outstanding"] for r in open_bills)
    overdue = sum(r["outstanding"] for r in open_bills if r["days_to_due"] < 0)
    by_party = defaultdict(lambda: {"outstanding": 0, "overdue": 0, "bills": 0, "oldest": 0})
    for r in open_bills:
        p = by_party[r["party"]]
        p["outstanding"] += r["outstanding"]
        p["bills"] += 1
        if r["days_to_due"] < 0:
            p["overdue"] += r["outstanding"]
            p["oldest"] = max(p["oldest"], -r["days_to_due"])
    parties = sorted(({"name": k, **v} for k, v in by_party.items()), key=lambda x: -x["outstanding"])
    top_overdue = sorted((p for p in parties if p["overdue"] > 0), key=lambda x: -x["overdue"])[:5]

    sales = lambda a, b: q(con, "SELECT COALESCE(ROUND(SUM(amount)),0) AS s, COUNT(*) AS n FROM sale_bill WHERE bill_date BETWEEN ? AND ?", a, b)[0]
    facts = {
        "sales_yesterday": sales(yday, yday), "sales_today": sales(t, t), "sales_month": sales(m_start, t),
        "outstanding": outstanding, "overdue": overdue, "open_bills": len(open_bills),
        "due_today": sum(r["outstanding"] for r in open_bills if r["days_to_due"] == 0),
        "due_2d": sum(r["outstanding"] for r in open_bills if 0 <= r["days_to_due"] <= 2),
        "due_5d": sum(r["outstanding"] for r in open_bills if 0 <= r["days_to_due"] <= 5),
    }
    top_sellers = q(con, "SELECT l.name AS party, ROUND(SUM(b.amount)) AS sales, COUNT(*) AS bills FROM sale_bill b "
                         "JOIN ledger l ON l.id = b.party_id WHERE b.bill_date >= ? GROUP BY l.id ORDER BY sales DESC LIMIT 5", d90)
    cat30 = q(con, "SELECT i.category AS cat, ROUND(SUM(l.qty * l.rate * 1.05)) AS sales, SUM(l.qty) AS pcs FROM sale_bill b "
                   "JOIN sale_bill_line l ON l.bill_id = b.id JOIN item i ON i.id = l.item_id WHERE b.bill_date >= ? "
                   "GROUP BY i.category ORDER BY sales DESC", d30)
    collectors = q(con, "SELECT l.collector, COUNT(*) AS bills, ROUND(SUM(b.amount - b.received_amount)) AS outstanding "
                        "FROM sale_bill b JOIN ledger l ON l.id = b.party_id WHERE b.received_amount < b.amount "
                        "GROUP BY l.collector ORDER BY outstanding DESC")

    # ---- use case 1: the 'sheet' and the messages -------------------------
    new_bills = q(con, "SELECT b.id, b.bill_no, b.bill_date, b.due_date, ROUND(b.amount) AS amount, l.name AS party, l.id AS pid "
                       "FROM sale_bill b JOIN ledger l ON l.id = b.party_id WHERE b.bill_date = ? ORDER BY b.id DESC LIMIT 12", yday)
    for r in new_bills:
        r["phone"] = phone(r.pop("pid"))
        r["message"] = TEMPLATES["bill_generated"].format(party=r["party"], bill_no=r["bill_no"], bill_date=r["bill_date"],
                                                          amount=f"{int(r['amount']):,}", due=r["due_date"])
    reminders = []
    for r in sorted(open_bills, key=lambda x: x["days_to_due"]):
        if r["days_to_due"] in (2, 5):
            key = "reminder_2d" if r["days_to_due"] == 2 else "reminder_5d"
            reminders.append({"bill_no": r["bill_no"], "party": r["party"], "amount": r["outstanding"], "due": r["due_date"],
                              "days": r["days_to_due"], "phone": phone(r["party_id"]),
                              "message": TEMPLATES[key].format(party=r["party"], bill_no=r["bill_no"], amount=f"{int(r['outstanding']):,}",
                                                               due=r["due_date"], days=r["days_to_due"])})
    # ---- use case 2: nudges ------------------------------------------------
    disp = {r[0] for r in con.execute("SELECT order_id FROM challan")}
    late_orders = []
    for o in q(con, "SELECT o.id, o.order_no, o.order_date, o.delivery_days, l.name AS party, l.salesman FROM sale_order o "
                    "JOIN ledger l ON l.id = o.party_id WHERE o.closed = 0 AND o.approved = 1"):
        due = dt.date.fromisoformat(o["order_date"]) + dt.timedelta(days=o["delivery_days"])
        late = (TODAY - due).days
        if o["id"] not in disp and 0 < late <= STALE:
            late_orders.append({"order_no": o["order_no"], "party": o["party"], "salesman": o["salesman"], "due": due.isoformat(), "days": late})
    stale_orders = sum(1 for o in q(con, "SELECT o.id, o.order_date, o.delivery_days FROM sale_order o WHERE o.closed = 0 AND o.approved = 1")
                       if o["id"] not in disp and (TODAY - (dt.date.fromisoformat(o["order_date"]) + dt.timedelta(days=o["delivery_days"]))).days > STALE)
    late_orders.sort(key=lambda x: -x["days"])
    og = defaultdict(list)
    for o in late_orders:
        o["message"] = TEMPLATES["order_late"].format(**o)
        og[o["salesman"]].append(o)
    order_groups = [{"to": k, "count": len(v), "worst": v[0]["days"], "items": v[:6]} for k, v in sorted(og.items(), key=lambda kv: -len(kv[1]))]

    ordered = defaultdict(int); recv = defaultdict(int)
    for r in con.execute("SELECT po_id, qty FROM purchase_order_line"):
        ordered[r[0]] += r[1]
    for r in con.execute("SELECT po_id, qty FROM purchase_receipt"):
        recv[r[0]] += r[1]
    late_pos = []
    for p in q(con, "SELECT p.id, p.po_no, p.po_date, p.delivery_days, l.name AS supplier FROM purchase_order p "
                    "JOIN ledger l ON l.id = p.supplier_id WHERE p.closed = 0 AND p.approved = 1"):
        due = dt.date.fromisoformat(p["po_date"]) + dt.timedelta(days=p["delivery_days"])
        late = (TODAY - due).days
        pending = ordered[p["id"]] - recv[p["id"]]
        if 0 < late <= STALE and pending > 0:
            late_pos.append({"po_no": p["po_no"], "supplier": p["supplier"], "pending": pending, "due": due.isoformat(), "days": late})
    late_pos.sort(key=lambda x: -x["days"])
    pg = defaultdict(list)
    for p in late_pos:
        p["message"] = TEMPLATES["po_late"].format(**p)
        pg[p["supplier"]].append(p)
    po_groups = [{"to": k, "count": len(v), "worst": v[0]["days"], "pending": sum(x["pending"] for x in v), "items": v[:5]}
                 for k, v in sorted(pg.items(), key=lambda kv: -len(kv[1]))]

    return {
        "label": COMPANIES[code], "facts": facts,
        "digest_inputs": {"late_orders": len(late_orders), "late_pos": len(late_pos), "stale_orders": stale_orders,
                          "worst_order": late_orders[0] if late_orders else None},
        "new_bills": new_bills, "reminders": reminders[:14], "reminder_counts": {
            "d2": sum(1 for r in reminders if r["days"] == 2), "d5": sum(1 for r in reminders if r["days"] == 5)},
        "order_groups": order_groups[:6], "po_groups": po_groups[:6],
        "late_orders": late_orders[:8], "late_pos": late_pos[:8],
        "parties": parties[:160], "top_overdue": top_overdue, "top_sellers": top_sellers, "cat30": cat30, "collectors": collectors,
    }


if __name__ == "__main__":
    out = {"as_of": TODAY.isoformat(), "templates": TEMPLATES, "companies": {c: build(c) for c in COMPANIES}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for c, v in out["companies"].items():
        f = v["facts"]
        print(f"{c}: yesterday {f['sales_yesterday']['s']:,.0f} ({f['sales_yesterday']['n']} bills) | outstanding {f['outstanding']:,.0f} | "
              f"new bills {len(v['new_bills'])} | reminders {v['reminder_counts']} | late orders {v['digest_inputs']['late_orders']} | late POs {v['digest_inputs']['late_pos']}")
    print("wrote", OUT.resolve())
