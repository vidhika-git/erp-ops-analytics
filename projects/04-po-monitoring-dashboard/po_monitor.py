#!/usr/bin/env python3
"""Purchase-order monitor: pipeline stage, lateness, supplier scorecard.

Stage logic (mirrors the ERP's flags):
  Awaiting verification -> Awaiting approval -> Approved / open -> Part received -> Closed
Due date = PO date + delivery days. 'Late' = past due and not closed.
Supplier on-time rate = share of CLOSED POs whose last receipt came on or before the due date (+1 day grace).

Usage: python po_monitor.py
"""
import datetime as dt
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / ".." / ".." / "data"
OUT = HERE / ".." / ".." / "site" / "data" / "po_monitor.json"
TODAY = dt.date(2026, 12, 23)
COMPANIES = {"company_a": "Company A", "company_b": "Company B (Mumbai)", "company_c": "Company C (Roots)"}
GRACE = 1
STALE_DAYS = 120        # open and later than this = forgotten balance; reported separately, not chased
LOOKBACK = 400          # days of PO history shown


def d(s):
    return dt.date.fromisoformat(s)


def run(code):
    con = sqlite3.connect(f"file:{(DATA / (code + '.db')).resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sup = {r["id"]: r["name"] for r in con.execute("SELECT id,name FROM ledger WHERE kind='Supplier'")}
    ordered = defaultdict(int); value = defaultdict(float)
    for r in con.execute("SELECT po_id, qty, rate FROM purchase_order_line"):
        ordered[r[0]] += r[1]; value[r[0]] += r[1] * r[2]
    received = defaultdict(int); last_rc = {}
    for r in con.execute("SELECT po_id, qty, receipt_date FROM purchase_receipt"):
        received[r[0]] += r[1]
        if r[0] not in last_rc or r[2] > last_rc[r[0]]:
            last_rc[r[0]] = r[2]

    rows, score = [], defaultdict(lambda: {"pos": 0, "closed": 0, "on_time": 0, "delay_sum": 0, "open_value": 0.0, "late_open": 0})
    for p in con.execute("SELECT * FROM purchase_order ORDER BY po_date DESC"):
        due = d(p["po_date"]) + dt.timedelta(days=p["delivery_days"])
        recv_pct = round(100 * received[p["id"]] / ordered[p["id"]]) if ordered[p["id"]] else 0
        if p["closed"]:
            stage = "Closed"
        elif not p["verified"]:
            stage = "Awaiting verification"
        elif not p["approved"]:
            stage = "Awaiting approval"
        elif received[p["id"]] > 0:
            stage = "Part received"
        else:
            stage = "Approved - open"
        late_days = max(0, (TODAY - due).days) if stage != "Closed" else 0
        s = score[p["supplier_id"]]
        s["pos"] += 1
        if p["closed"]:
            s["closed"] += 1
            delay = (d(p["closed_date"]) - due).days
            s["delay_sum"] += delay
            s["on_time"] += 1 if delay <= GRACE else 0
        else:
            open_val = value[p["id"]] * (1 - recv_pct / 100)
            s["open_value"] += open_val
            if late_days > 0 and p["approved"]:
                s["late_open"] += 1
        if (TODAY - d(p["po_date"])).days <= LOOKBACK:
            rows.append({"po_no": p["po_no"], "po_date": p["po_date"], "supplier": sup[p["supplier_id"]], "due": due.isoformat(),
                         "stage": stage, "recv_pct": recv_pct, "value": round(value[p["id"]]),
                         "late_days": late_days, "days_to_due": (due - TODAY).days,
                         "waiting_days": (TODAY - d(p["po_date"])).days if stage in ("Awaiting verification", "Awaiting approval") else 0})

    stages = ["Awaiting verification", "Awaiting approval", "Approved - open", "Part received", "Closed"]
    funnel = [{"stage": s, "count": sum(1 for r in rows if r["stage"] == s), "value": sum(r["value"] for r in rows if r["stage"] == s)} for s in stages]
    open_rows = [r for r in rows if r["stage"] != "Closed"]
    live = [r for r in open_rows if r["stage"] in ("Approved - open", "Part received")]
    late = [r for r in live if 0 < r["late_days"] <= STALE_DAYS]
    stale = [r for r in live if r["late_days"] > STALE_DAYS]       # forgotten balances: close or cancel, don't chase
    due_soon = [r for r in open_rows if 0 <= r["days_to_due"] <= 7 and r["stage"] in ("Approved - open", "Part received")]
    stuck = [r for r in open_rows if r["stage"] in ("Awaiting verification", "Awaiting approval") and r["waiting_days"] > 3]
    board = []
    for sid, s in score.items():
        board.append({"supplier": sup[sid], "pos": s["pos"], "closed": s["closed"],
                      "on_time_pct": round(100 * s["on_time"] / s["closed"]) if s["closed"] else None,
                      "avg_delay_days": round(s["delay_sum"] / s["closed"], 1) if s["closed"] else None,
                      "open_value": round(s["open_value"]), "late_open": s["late_open"]})
    board.sort(key=lambda x: (x["on_time_pct"] is None, x["on_time_pct"] or 0))
    return {"label": COMPANIES[code],
            "kpis": {"open_pos": len(open_rows), "open_value": sum(round(r["value"] * (1 - r["recv_pct"] / 100)) for r in open_rows),
                     "late": len(late), "stale": len(stale), "stale_value": sum(round(r["value"] * (1 - r["recv_pct"] / 100)) for r in stale),
                     "due_7d": len(due_soon), "stuck_approval": len(stuck),
                     "on_time_pct": round(sum(b["on_time_pct"] * b["closed"] for b in board if b["on_time_pct"] is not None) /
                                          max(1, sum(b["closed"] for b in board if b["on_time_pct"] is not None)))},
            "funnel": funnel, "late": sorted(late, key=lambda r: -r["late_days"])[:60],
            "due_soon": sorted(due_soon, key=lambda r: r["days_to_due"]), "stuck": sorted(stuck, key=lambda r: -r["waiting_days"])[:40],
            "suppliers": board, "all": rows[:500]}


if __name__ == "__main__":
    out = {"as_of": TODAY.isoformat(), "companies": {c: run(c) for c in COMPANIES}}
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for c, v in out["companies"].items():
        print(c, v["kpis"])
