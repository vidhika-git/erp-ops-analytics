#!/usr/bin/env python3
"""Nightly report builder: ERP tables -> one JSON the reporting web app reads.

Reports (per company):
  daily_bills    last 30 days: bills + sales per day (what dispatch checks each morning)
  weekly_register last 12 ISO weeks: bills, sales, returns-free net, by category
  dues           unpaid bills with days-to-due, bucketed (due in <=2d, <=5d, overdue 1-30 / 31-60 / 60+)
  collectors     outstanding split per collector (the CRM follow-up lists)
  top_parties    top 10 customers by 90-day sales
  recent_bills   bill register for the last 14 days (filterable in the UI)
Re-running is idempotent: the output file is rewritten, never appended.

Usage: python build_reports.py
"""
import datetime as dt
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / ".." / ".." / "data"
OUT = HERE / ".." / ".." / "site" / "data" / "reports.json"
TODAY = dt.date(2026, 12, 23)
COMPANIES = {"company_a": "Company A", "company_b": "Company B (Mumbai)", "company_c": "Company C (Roots)"}


def q(con, sql, *a):
    cur = con.execute(sql, a)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def bucket(days_to_due):
    if days_to_due < -60:
        return "Overdue 60+"
    if days_to_due < -30:
        return "Overdue 31-60"
    if days_to_due < 0:
        return "Overdue 1-30"
    if days_to_due <= 2:
        return "Due in 0-2 days"
    if days_to_due <= 5:
        return "Due in 3-5 days"
    return "Not yet due"


def build(code):
    con = sqlite3.connect(f"file:{(DATA / (code + '.db')).resolve().as_posix()}?mode=ro", uri=True)
    t = TODAY.isoformat()
    d30 = (TODAY - dt.timedelta(days=29)).isoformat()
    d14 = (TODAY - dt.timedelta(days=13)).isoformat()
    d90 = (TODAY - dt.timedelta(days=90)).isoformat()

    daily = q(con, "SELECT bill_date AS d, COUNT(*) AS bills, ROUND(SUM(amount)) AS sales FROM sale_bill "
                   "WHERE bill_date BETWEEN ? AND ? GROUP BY bill_date ORDER BY bill_date", d30, t)

    weeks = q(con, "SELECT strftime('%Y-W%W', bill_date) AS wk, MIN(bill_date) AS from_d, COUNT(*) AS bills, "
                   "ROUND(SUM(amount)) AS sales FROM sale_bill WHERE bill_date >= ? GROUP BY wk ORDER BY wk",
              (TODAY - dt.timedelta(days=7 * 12)).isoformat())
    cat_week = q(con, "SELECT strftime('%Y-W%W', b.bill_date) AS wk, i.category AS cat, SUM(l.qty*l.rate*1.05) AS sales "
                      "FROM sale_bill b JOIN sale_bill_line l ON l.bill_id=b.id JOIN item i ON i.id=l.item_id "
                      "WHERE b.bill_date >= ? GROUP BY wk, cat", (TODAY - dt.timedelta(days=7 * 12)).isoformat())
    by = {}
    for r in cat_week:
        by.setdefault(r["wk"], {})[r["cat"]] = round(r["sales"])
    for w in weeks:
        w["by_category"] = by.get(w["wk"], {})

    dues_raw = q(con, "SELECT b.bill_no, b.bill_date, b.due_date, l.name AS party, l.city, l.collector, "
                      "ROUND(b.amount - b.received_amount) AS outstanding, "
                      "CAST(julianday(b.due_date) - julianday(?) AS INT) AS days_to_due "
                      "FROM sale_bill b JOIN ledger l ON l.id=b.party_id WHERE b.received_amount < b.amount "
                      "ORDER BY b.due_date", t)
    for r in dues_raw:
        r["bucket"] = bucket(r["days_to_due"])
    buckets = {}
    for r in dues_raw:
        b = buckets.setdefault(r["bucket"], {"bucket": r["bucket"], "bills": 0, "amount": 0})
        b["bills"] += 1
        b["amount"] += r["outstanding"]
    order = ["Due in 0-2 days", "Due in 3-5 days", "Not yet due", "Overdue 1-30", "Overdue 31-60", "Overdue 60+"]
    buckets = [buckets[k] for k in order if k in buckets]

    coll = q(con, "SELECT l.collector, COUNT(DISTINCT l.id) AS parties, COUNT(*) AS bills, "
                  "ROUND(SUM(b.amount-b.received_amount)) AS outstanding, "
                  "ROUND(SUM(CASE WHEN b.due_date < ? THEN b.amount-b.received_amount ELSE 0 END)) AS overdue "
                  "FROM sale_bill b JOIN ledger l ON l.id=b.party_id WHERE b.received_amount < b.amount "
                  "GROUP BY l.collector ORDER BY outstanding DESC", t)

    top = q(con, "SELECT l.name AS party, l.city, l.salesman, COUNT(*) AS bills, ROUND(SUM(b.amount)) AS sales "
                 "FROM sale_bill b JOIN ledger l ON l.id=b.party_id WHERE b.bill_date >= ? "
                 "GROUP BY l.id ORDER BY sales DESC LIMIT 10", d90)

    recent = q(con, "SELECT b.bill_no, b.bill_date, l.name AS party, l.city, l.salesman, ROUND(b.amount) AS amount, "
                    "CASE WHEN b.received_amount >= b.amount THEN 'Paid' ELSE 'Open' END AS status "
                    "FROM sale_bill b JOIN ledger l ON l.id=b.party_id WHERE b.bill_date >= ? "
                    "ORDER BY b.bill_date DESC, b.id DESC", d14)

    month_sales = q(con, "SELECT SUM(amount) AS s, COUNT(*) AS n FROM sale_bill WHERE bill_date >= '2026-12-01'")[0]
    out_total = sum(r["outstanding"] for r in dues_raw)
    overdue_total = sum(r["outstanding"] for r in dues_raw if r["days_to_due"] < 0)
    return {
        "label": COMPANIES[code],
        "kpis": {"month_sales": round(month_sales["s"] or 0), "month_bills": month_sales["n"],
                 "outstanding": out_total, "overdue": overdue_total,
                 "due_5d": sum(r["outstanding"] for r in dues_raw if 0 <= r["days_to_due"] <= 5)},
        "daily_bills": daily, "weekly_register": weeks, "dues_buckets": buckets,
        "dues": [r for r in dues_raw if r["days_to_due"] <= 5][:600],
        "collectors": coll, "top_parties": top, "recent_bills": recent,
    }


if __name__ == "__main__":
    out = {"as_of": TODAY.isoformat(), "companies": {c: build(c) for c in COMPANIES}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for c, v in out["companies"].items():
        k = v["kpis"]
        print(f"{c}: month sales {k['month_sales']:,} | outstanding {k['outstanding']:,} | overdue {k['overdue']:,} | dues rows {len(v['dues'])}")
    print("wrote", OUT.resolve())
