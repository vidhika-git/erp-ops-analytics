#!/usr/bin/env python3
"""Sales-order reconciliation: order -> challan (dispatch) -> bill -> accounting voucher.

Instead of totals it emits EXCEPTIONS, each with a reason code, severity, value at stake and
a suggested action. Tolerances keep rounding noise out of the list.

Reason codes
  R1 NOT_DISPATCHED      approved order past its delivery promise, nothing dispatched, still open
  R2 DISPATCHED_NOT_BILLED  challan older than the grace period with no bill
  R3 OVER_BILLED         billed qty > dispatched qty for an item
  R4 BILLED_ON_CLOSED    bill raised after the order was closed
  R5 NO_ORDER_LINK       bill with no order and no challan
  R6 VOUCHER_MISSING     bill never posted to the accounting voucher book
  R7 VOUCHER_MISMATCH    voucher amount differs from bill beyond tolerance
  R8 SHORT_SHIPPED_OPEN  partly dispatched, still open long after the promise

Usage: python reconcile.py
"""
import datetime as dt
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / ".." / ".." / "data"
OUT = HERE / ".." / ".." / "site" / "data" / "reconciliation.json"
TODAY = dt.date(2026, 12, 23)
COMPANIES = {"company_a": "Company A", "company_b": "Company B (Mumbai)", "company_c": "Company C (Roots)"}

GRACE_BILL_DAYS = 2          # challan -> bill lag we tolerate
AMOUNT_TOL = 1.00            # rupees: rounding noise is not an exception
RECENT_ORDER_DAYS = 180      # working window: older exceptions are counted, not listed
DIRECT_BILL_FLOOR = 30000    # counter sales below this are normal; only larger order-less bills are flagged

META = {
    "R1": ("Not dispatched (past promise)", "high", "Call party / dispatch team; cancel or reschedule"),
    "R2": ("Dispatched but not billed", "high", "Raise the bill - revenue is unbooked"),
    "R3": ("Over-billed vs dispatched qty", "high", "Issue credit note or correct the bill"),
    "R4": ("Billed after order closed", "medium", "Check if the closure was premature"),
    "R5": ("Bill has no order/challan", "low", "Confirm it is a counter sale; link or document"),
    "R6": ("Voucher missing in books", "high", "Re-post the voucher to accounts"),
    "R7": ("Voucher amount mismatch", "medium", "Correct voucher or bill; find the sundry difference"),
    "R8": ("Short-shipped and still open", "medium", "Dispatch balance or close the order"),
}


def d(s):
    return dt.date.fromisoformat(s) if s else None


def run(code):
    con = sqlite3.connect(f"file:{(DATA / (code + '.db')).resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    party = {r["id"]: r["name"] for r in con.execute("SELECT id,name FROM ledger")}
    ex = []
    older = [0]
    cutoff = TODAY - dt.timedelta(days=RECENT_ORDER_DAYS)

    def add(rc, ref, party_id, value, detail, on=None):
        if on and d(on) < cutoff:          # outside the working window: counted, not listed
            older[0] += 1
            return
        name, sev, action = META[rc]
        ex.append({"code": rc, "reason": name, "severity": sev, "ref": ref, "party": party.get(party_id, "-"),
                   "value": round(value or 0), "detail": detail, "action": action, "date": on})

    # per-order ordered / dispatched / billed quantities
    ordered = defaultdict(lambda: defaultdict(int)); dispatched = defaultdict(lambda: defaultdict(int))
    billed = defaultdict(lambda: defaultdict(int)); rate = {}
    for r in con.execute("SELECT order_id,item_id,qty,rate FROM sale_order_line"):
        ordered[r[0]][r[1]] += r[2]; rate[(r[0], r[1])] = r[3]
    for r in con.execute("SELECT c.order_id,l.item_id,l.qty FROM challan_line l JOIN challan c ON c.id=l.challan_id"):
        dispatched[r[0]][r[1]] += r[2]
    for r in con.execute("SELECT b.order_id,l.item_id,l.qty FROM sale_bill_line l JOIN sale_bill b ON b.id=l.bill_id WHERE b.order_id IS NOT NULL"):
        billed[r[0]][r[1]] += r[2]

    stale = 0
    for o in con.execute("SELECT * FROM sale_order"):
        od = d(o["order_date"]); age = (TODAY - od).days
        promise = od + dt.timedelta(days=o["delivery_days"])
        disp_total = sum(dispatched[o["id"]].values())
        ord_val = sum(q * rate[(o["id"], it)] for it, q in ordered[o["id"]].items())
        if o["approved"] and not o["closed"] and disp_total == 0 and TODAY > promise:
            if age > RECENT_ORDER_DAYS:
                stale += 1
            else:
                add("R1", o["order_no"], o["party_id"], ord_val, f"promised {promise}, {(TODAY - promise).days} days late", o["order_date"])
        elif o["approved"] and not o["closed"] and 0 < disp_total and any(
                dispatched[o["id"]][it] < q for it, q in ordered[o["id"]].items()) and (TODAY - promise).days > 30:
            if age <= RECENT_ORDER_DAYS:
                short = sum((q - dispatched[o["id"]][it]) * rate[(o["id"], it)] for it, q in ordered[o["id"]].items() if dispatched[o["id"]][it] < q)
                add("R8", o["order_no"], o["party_id"], short, f"balance of ordered qty never shipped; promise was {promise}", o["order_date"])
        for it, bq in billed[o["id"]].items():
            if bq > dispatched[o["id"]][it]:
                add("R3", o["order_no"], o["party_id"], (bq - dispatched[o["id"]][it]) * rate.get((o["id"], it), 0),
                    f"item {it}: billed {bq} vs dispatched {dispatched[o['id']][it]}", o["order_date"])

    # challans with no bill
    for c in con.execute("""SELECT c.id, c.challan_no, c.challan_date, o.party_id,
                                   (SELECT SUM(l.qty*sl.rate) FROM challan_line l JOIN sale_order_line sl
                                      ON sl.order_id=c.order_id AND sl.item_id=l.item_id WHERE l.challan_id=c.id) AS val
                            FROM challan c JOIN sale_order o ON o.id=c.order_id
                            WHERE NOT EXISTS (SELECT 1 FROM sale_bill b WHERE b.challan_id=c.id)"""):
        if (TODAY - d(c["challan_date"])).days > GRACE_BILL_DAYS:
            add("R2", c["challan_no"], c["party_id"], (c["val"] or 0) * 1.05,
                f"dispatched {c['challan_date']}, no bill after {(TODAY - d(c['challan_date'])).days} days", c["challan_date"])

    # billed after close / no order link
    for b in con.execute("""SELECT b.*, o.closed, o.closed_date, o.order_no FROM sale_bill b
                            LEFT JOIN sale_order o ON o.id=b.order_id"""):
        if b["order_id"] and b["closed"] and b["closed_date"] and b["bill_date"] > b["closed_date"]:
            add("R4", b["bill_no"], b["party_id"], b["amount"], f"order {b['order_no']} closed {b['closed_date']}, billed {b['bill_date']}", b["bill_date"])
        if b["order_id"] is None and b["challan_id"] is None and b["amount"] >= DIRECT_BILL_FLOOR:
            add("R5", b["bill_no"], b["party_id"], b["amount"], "direct bill, no order or challan", b["bill_date"])

    # accounting voucher check
    vouchers = {r["ref_no"]: r["amount"] for r in con.execute("SELECT ref_no, amount FROM tally_voucher WHERE vtype='Sales'")}
    rounding_ok = 0
    for b in con.execute("SELECT bill_no, bill_date, party_id, amount FROM sale_bill"):
        if b["bill_no"] not in vouchers:
            add("R6", b["bill_no"], b["party_id"], b["amount"], "no Sales voucher found for this bill number", b["bill_date"])
        else:
            diff = vouchers[b["bill_no"]] - b["amount"]
            if abs(diff) > AMOUNT_TOL:
                add("R7", b["bill_no"], b["party_id"], abs(diff), f"bill {b['amount']:,.2f} vs voucher {vouchers[b['bill_no']]:,.2f} (diff {diff:+,.2f})", b["bill_date"])
            elif abs(diff) > 0:
                rounding_ok += 1

    totals = {"orders": con.execute("SELECT COUNT(*) FROM sale_order").fetchone()[0],
              "bills": con.execute("SELECT COUNT(*) FROM sale_bill").fetchone()[0],
              "billed_value": round(con.execute("SELECT SUM(amount) FROM sale_bill").fetchone()[0])}
    by_code = defaultdict(lambda: [0, 0])
    for e in ex:
        by_code[e["code"]][0] += 1; by_code[e["code"]][1] += e["value"]
    summary = [{"code": k, "reason": META[k][0], "severity": META[k][1], "count": v[0], "value": v[1]} for k, v in sorted(by_code.items())]
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    ex.sort(key=lambda e: (sev_rank[e["severity"]], -e["value"]))
    return {"label": COMPANIES[code], "totals": totals, "summary": summary, "stale_open_orders_ignored": stale + older[0],
            "rounding_diffs_tolerated": rounding_ok, "exceptions": ex[:900], "exception_count": len(ex),
            "config": {"grace_bill_days": GRACE_BILL_DAYS, "amount_tolerance": AMOUNT_TOL, "recent_order_days": RECENT_ORDER_DAYS}}


if __name__ == "__main__":
    out = {"as_of": TODAY.isoformat(), "meta": {k: {"reason": v[0], "severity": v[1], "action": v[2]} for k, v in META.items()},
           "companies": {c: run(c) for c in COMPANIES}}
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for c, v in out["companies"].items():
        print(f"{c}: {v['totals']['orders']} orders, {v['totals']['bills']} bills -> {v['exception_count']} exceptions "
              f"(stale ignored {v['stale_open_orders_ignored']}, rounding tolerated {v['rounding_diffs_tolerated']})")
        for s in v["summary"]:
            print(f"   {s['code']} {s['reason']:<34} {s['count']:>4}  ₹{s['value']:,}")
