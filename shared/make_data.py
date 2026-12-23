#!/usr/bin/env python3
"""Synthetic, ERP-shaped dataset generator for the portfolio demos.

NO real company data is used. Table shapes mirror what a wholesale / apparel ERP
holds (parties, items, sale orders, challans, bills, purchase orders, receipts,
accounting vouchers) but every name, rate and quantity is randomly generated.

Three company databases are produced (mirrors a multi-entity setup):
    data/company_a.db  data/company_b.db  data/company_c.db

A handful of realistic data-quality problems are injected on purpose so the
reconciliation / monitoring projects have something real to find.

Usage:  python make_data.py
"""
import datetime as dt
import math
import os
import random
import sqlite3

TODAY = dt.date(2026, 12, 23)          # fixed "now" so demos are reproducible
START = dt.date(2024, 1, 1)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")

COMPANIES = {
    "company_a": dict(seed=11, scale=1.00, label="Company A (demo wholesale)"),
    "company_b": dict(seed=22, scale=0.55, label="Company B (demo Mumbai branch)"),
    "company_c": dict(seed=33, scale=0.30, label="Company C (demo roots label)"),
}

SCHEMA = """
CREATE TABLE ledger (
  id INTEGER PRIMARY KEY, name TEXT, city TEXT, kind TEXT,            -- Customer / Supplier
  credit_days INTEGER, collector TEXT, salesman TEXT, lateness_mean REAL, lateness_sd REAL);
CREATE TABLE item (
  id INTEGER PRIMARY KEY, design_code TEXT, name TEXT, category TEXT, colour TEXT, rate REAL);
CREATE TABLE sale_order (
  id INTEGER PRIMARY KEY, order_no TEXT, order_date TEXT, party_id INTEGER, po_no TEXT,
  delivery_days INTEGER, approved INTEGER, closed INTEGER, closed_date TEXT);
CREATE TABLE sale_order_line (order_id INTEGER, item_id INTEGER, qty INTEGER, rate REAL);
CREATE TABLE challan (id INTEGER PRIMARY KEY, challan_no TEXT, challan_date TEXT, order_id INTEGER);
CREATE TABLE challan_line (challan_id INTEGER, item_id INTEGER, qty INTEGER);
CREATE TABLE sale_bill (
  id INTEGER PRIMARY KEY, bill_no TEXT, bill_date TEXT, party_id INTEGER, order_id INTEGER,
  challan_id INTEGER, amount REAL, due_date TEXT, received_amount REAL, received_date TEXT);
CREATE TABLE sale_bill_line (bill_id INTEGER, item_id INTEGER, qty INTEGER, rate REAL);
CREATE TABLE purchase_order (
  id INTEGER PRIMARY KEY, po_no TEXT, po_date TEXT, supplier_id INTEGER, delivery_days INTEGER,
  verified INTEGER, approved INTEGER, closed INTEGER, closed_date TEXT);
CREATE TABLE purchase_order_line (po_id INTEGER, item_id INTEGER, qty INTEGER, rate REAL);
CREATE TABLE purchase_receipt (id INTEGER PRIMARY KEY, po_id INTEGER, receipt_date TEXT, item_id INTEGER, qty INTEGER);
CREATE TABLE tally_voucher (
  id INTEGER PRIMARY KEY, vtype TEXT, ref_no TEXT, vdate TEXT, party_id INTEGER, amount REAL);
CREATE TABLE stock_snapshot (item_id INTEGER PRIMARY KEY, qty INTEGER, as_of TEXT);
"""

W1 = ["Shree", "Om", "Raj", "Sai", "Krishna", "Lakshmi", "Ganesh", "Mahavir", "Star", "Royal",
      "Metro", "Anand", "Vishal", "Jai", "Nandini", "Heera", "Kesar", "Mayur", "Pooja", "Trisha"]
W2 = ["Fashions", "Garments", "Textiles", "Traders", "Emporium", "Collections", "Boutique",
      "Sarees", "Creations", "Fabrics", "Enterprises", "Retail"]
CITIES = ["Surat", "Mumbai", "Delhi", "Jaipur", "Kolkata", "Ahmedabad", "Indore", "Lucknow",
          "Chennai", "Bengaluru", "Hyderabad", "Pune"]
COLLECTORS = ["Collector A", "Collector B", "Collector C", "Collector D"]
SALESMEN = ["Sales 1", "Sales 2", "Sales 3", "Sales 4", "Sales 5"]
CATS = {                       # category -> (code, base weight, base rate)
    "Kurti": ("KU", 3.0, 650),
    "Saree": ("SA", 2.4, 1800),
    "Lehenga": ("LE", 1.0, 5200),
    "Gown": ("GO", 1.1, 3200),
    "Dupatta": ("DU", 1.4, 480),
    "Co-ord Set": ("CO", 1.6, 1400),
}
COLOURS = ["Maroon", "Navy", "Teal", "Mustard", "Pink", "Black", "Ivory", "Green", "Wine", "Peach"]


def gauss(x, mu, s):
    return math.exp(-((x - mu) ** 2) / (2 * s * s))


def season(cat, d):
    doy = d.timetuple().tm_yday
    if cat in ("Saree", "Lehenga", "Gown"):
        return 1 + 1.4 * gauss(doy, 300, 22) + 0.6 * gauss(doy, 45, 18)       # festive + wedding
    if cat == "Kurti":
        return 1 + 0.6 * gauss(doy, 115, 35) + 0.25 * gauss(doy, 300, 20)       # summer lift
    if cat == "Dupatta":
        return 1 + 0.8 * gauss(doy, 300, 28)
    return 1 + 0.35 * gauss(doy, 200, 45)


def trend(d):
    return 1 + 0.14 * ((d - START).days / 365.0)


def poisson(rng, lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(rng.gauss(lam, math.sqrt(lam))))
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        k += 1
        p *= rng.random()
        if p <= L:
            return k - 1


def iso(d):
    return d.isoformat()


def build(name, cfg):
    rng = random.Random(cfg["seed"])
    scale = cfg["scale"]
    path = os.path.join(OUT, name + ".db")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)

    # ---------------- masters ----------------
    n_cust = max(14, int(40 * scale))
    n_sup = max(5, int(9 * scale)) + 2
    used = set()
    ledgers = []

    def party_name():
        while True:
            n = f"{rng.choice(W1)} {rng.choice(W2)}"
            if n not in used:
                used.add(n)
                return n

    lid = 0
    for _ in range(n_cust):
        lid += 1
        ledgers.append((lid, party_name(), rng.choice(CITIES), "Customer", rng.choice([15, 30, 30, 45, 60]),
                        rng.choice(COLLECTORS), rng.choice(SALESMEN), None, None))
    sup_ids = []
    for _ in range(n_sup):
        lid += 1
        sup_ids.append(lid)
        ledgers.append((lid, party_name() + " (Mfg)", rng.choice(CITIES), "Supplier", 30, None, None,
                        rng.uniform(-4, 6), rng.uniform(1.5, 5)))
    db.executemany("INSERT INTO ledger VALUES (?,?,?,?,?,?,?,?,?)", ledgers)
    cust_ids = [l[0] for l in ledgers if l[3] == "Customer"]
    cust_credit = {l[0]: l[4] for l in ledgers}

    items = []
    iid = 0
    cat_items = {c: [] for c in CATS}
    for cat, (code, w, base) in CATS.items():
        for k in range(6):
            iid += 1
            rate = round(base * rng.uniform(0.8, 1.35) / 5) * 5
            items.append((iid, f"{code}-{1000 + iid * 7}", f"{cat} {rng.choice(COLOURS)} {1000 + iid * 7}",
                          cat, rng.choice(COLOURS), rate))
            cat_items[cat].append((iid, rate, rng.lognormvariate(0, 0.6)))
    db.executemany("INSERT INTO item VALUES (?,?,?,?,?,?)", items)
    rate_of = {i[0]: i[5] for i in items}

    # ---------------- sales ----------------
    order_id = challan_id = bill_id = voucher_id = 0
    so_rows, sol_rows, ch_rows, chl_rows, b_rows, bl_rows, tv_rows = [], [], [], [], [], [], []
    disp_qty = {}                         # item -> total dispatched (for stock)
    last8 = {}                            # item -> recent units for stock snapshot

    def add_bill(party, order, challan, bdate, lines, direct=False):
        nonlocal bill_id, voucher_id
        bill_id += 1
        amount = round(sum(q * r for _, q, r in lines) * 1.05, 2)
        credit = cust_credit[party]
        due = bdate + dt.timedelta(days=credit)
        rec_amt, rec_date = 0.0, None
        pay_day = due + dt.timedelta(days=max(-5, int(rng.gauss(6, 14))))
        if rng.random() < 0.985 and pay_day <= TODAY:
            rec_amt, rec_date = amount, iso(pay_day)
        bno = f"SB/{bdate.year % 100}{bdate.month:02d}/{bill_id:05d}"
        b_rows.append((bill_id, bno, iso(bdate), party, order, challan, amount, iso(due), rec_amt, rec_date))
        for it, q, r in lines:
            bl_rows.append((bill_id, it, q, r))
        # accounting voucher (what the ERP pushes to the books)
        r = rng.random()
        if r < 0.015:
            pass                                                # voucher never posted
        else:
            vamt = amount
            if r < 0.030:
                vamt = round(amount + rng.choice([-0.5, 0.4, 0.3, -0.2]), 2)          # rounding noise
            elif r < 0.045:
                vamt = round(amount * (1 + rng.choice([-0.05, 0.05, -0.02, 0.1])), 2)  # real mismatch
            voucher_id += 1
            tv_rows.append((voucher_id, "Sales", bno, iso(bdate), party, vamt))
        return bill_id

    d = START
    cat_names = list(CATS)
    base_orders = 4.2 * scale
    while d <= TODAY:
        wd = d.weekday()
        wf = 0.35 if wd == 6 else (0.9 if wd == 5 else 1.05)
        mean_season = sum(season(c, d) * CATS[c][1] for c in cat_names) / sum(CATS[c][1] for c in cat_names)
        n = poisson(rng, base_orders * wf * mean_season * trend(d))
        for _ in range(n):
            order_id += 1
            party = rng.choice(cust_ids)
            dd = rng.choice([7, 10, 15, 15, 21, 30])
            approved = 1 if (rng.random() < 0.985 or (TODAY - d).days < 3) else 0
            n_lines = rng.choice([1, 2, 2, 3, 4])
            lines, seen = [], set()
            for _ in range(n_lines):
                weights = [CATS[c][1] * season(c, d) for c in cat_names]
                cat = rng.choices(cat_names, weights)[0]
                its = cat_items[cat]
                it, rate, _p = rng.choices(its, [x[2] for x in its])[0]
                if it in seen:
                    continue
                seen.add(it)
                lines.append((it, rng.choice([6, 12, 12, 18, 24, 30, 36, 48, 60]) * (2 if cat in ("Kurti", "Dupatta") else 1), rate))
            r = rng.random()
            plan = "full" if r < 0.82 else ("partial" if r < 0.92 else "none")
            base_delay = rng.randint(1, dd)
            if rng.random() < 0.18:
                base_delay += rng.randint(3, 20)                 # late dispatch
            disp_date = d + dt.timedelta(days=base_delay)
            closed, closed_date = 0, None
            po_no = f"PO-{rng.randint(1000, 9999)}" if rng.random() < 0.6 else None
            so_rows.append([order_id, f"SO/{d.year % 100}{d.month:02d}/{order_id:05d}", iso(d), party, po_no,
                            dd, approved, 0, None])
            for it, q, r_ in lines:
                sol_rows.append((order_id, it, q, r_))

            def dispatch(date, frac):
                nonlocal challan_id
                if date > TODAY or not approved:
                    return None
                challan_id += 1
                cl = [(it, max(6, int(round(q * frac / 6.0) * 6)) if frac < 1 else q, r_) for it, q, r_ in lines]
                ch_rows.append((challan_id, f"CH/{date.year % 100}{date.month:02d}/{challan_id:05d}", iso(date), order_id))
                for it, q, _ in cl:
                    chl_rows.append((challan_id, it, q))
                    disp_qty[it] = disp_qty.get(it, 0) + q
                    if (TODAY - date).days <= 56:
                        last8[it] = last8.get(it, 0) + q
                return challan_id, cl

            if plan in ("full", "partial") and approved:
                frac = 1.0 if plan == "full" else 0.55
                res = dispatch(disp_date, frac)
                if res:
                    cid, cl = res
                    bdate = disp_date + dt.timedelta(days=rng.choice([0, 0, 0, 1, 1, 2]))
                    if rng.random() > 0.025 and bdate <= TODAY:           # else: dispatched, never billed
                        bl = list(cl)
                        if rng.random() < 0.015:                          # over-billing
                            it, q, r_ = bl[0]
                            bl[0] = (it, q + 6, r_)
                        add_bill(party, order_id, cid, bdate, bl)
                    if plan == "partial":
                        if rng.random() < 0.5:
                            d2 = disp_date + dt.timedelta(days=rng.randint(4, 12))
                            rem = [(it, max(0, q_o - q_d), r_) for (it, q_o, r_), (_, q_d, _r) in zip(lines, cl)]
                            rem = [x for x in rem if x[1] > 0]
                            res2 = dispatch(d2, 1.0) if False else None
                            if rem and d2 <= TODAY:
                                challan_id += 1
                                ch_rows.append((challan_id, f"CH/{d2.year % 100}{d2.month:02d}/{challan_id:05d}", iso(d2), order_id))
                                for it, q, _ in rem:
                                    chl_rows.append((challan_id, it, q))
                                    disp_qty[it] = disp_qty.get(it, 0) + q
                                    if (TODAY - d2).days <= 56:
                                        last8[it] = last8.get(it, 0) + q
                                if rng.random() > 0.03 and d2 <= TODAY:
                                    add_bill(party, order_id, challan_id, d2, rem)
                                closed, closed_date = 1, iso(d2)
                        else:
                            if (TODAY - disp_date).days > 25 and rng.random() < 0.55:
                                closed, closed_date = 1, iso(disp_date + dt.timedelta(days=20))   # short-shipped & closed
                        if closed and rng.random() < 0.10:                # billed after the order was closed
                            lb = disp_date + dt.timedelta(days=rng.randint(25, 40))
                            if lb <= TODAY:
                                it, q, r_ = lines[0]
                                add_bill(party, order_id, None, lb, [(it, 6, r_)])
            if plan == "none" and (TODAY - d).days > 60 and rng.random() < 0.72:
                closed, closed_date = 1, iso(d + dt.timedelta(days=60))        # cancelled by the team; the rest rot open
            so_rows[-1][7], so_rows[-1][8] = closed, closed_date

        # direct (counter) sales – no order behind them
        for _ in range(poisson(rng, 0.35 * scale * wf)):
            party = rng.choice(cust_ids)
            cat = rng.choices(cat_names, [CATS[c][1] * season(c, d) for c in cat_names])[0]
            it, rate, _p = rng.choices(cat_items[cat], [x[2] for x in cat_items[cat]])[0]
            q = rng.choice([6, 12, 18])
            disp_qty[it] = disp_qty.get(it, 0) + q
            if (TODAY - d).days <= 56:
                last8[it] = last8.get(it, 0) + q
            add_bill(party, None, None, d, [(it, q, rate)], direct=True)
        d += dt.timedelta(days=1)

    db.executemany("INSERT INTO sale_order VALUES (?,?,?,?,?,?,?,?,?)", [tuple(r) for r in so_rows])
    db.executemany("INSERT INTO sale_order_line VALUES (?,?,?,?)", sol_rows)
    db.executemany("INSERT INTO challan VALUES (?,?,?,?)", ch_rows)
    db.executemany("INSERT INTO challan_line VALUES (?,?,?)", chl_rows)
    db.executemany("INSERT INTO sale_bill VALUES (?,?,?,?,?,?,?,?,?,?)", b_rows)
    db.executemany("INSERT INTO sale_bill_line VALUES (?,?,?,?)", bl_rows)
    db.executemany("INSERT INTO tally_voucher VALUES (?,?,?,?,?,?)", tv_rows)

    # ---------------- purchases ----------------
    po_id = rec_id = 0
    po_rows, pol_rows, rc_rows = [], [], []
    d = START
    while d <= TODAY:
        for _ in range(poisson(rng, 0.38 * scale * (1 + 0.5 * gauss(d.timetuple().tm_yday, 240, 30)))):
            po_id += 1
            sup = rng.choice(sup_ids)
            mean, sd = db.execute("SELECT lateness_mean, lateness_sd FROM ledger WHERE id=?", (sup,)).fetchone()
            dd = rng.choice([10, 15, 21, 30, 45])
            recent = (TODAY - d).days
            verified = 1 if (recent > 4 or rng.random() < 0.6) else 0
            approved = 1 if (verified and (recent > 12 or rng.random() < 0.75) and rng.random() < 0.97) else 0
            n_lines = rng.choice([1, 2, 2, 3])
            picked = rng.sample(range(1, len(items) + 1), n_lines)
            pl = []
            for it in picked:
                q = rng.choice([60, 120, 180, 240, 300, 360])
                r_ = round(rate_of[it] * rng.uniform(0.45, 0.6), 2)
                pl.append((po_id, it, q, r_))
            pol_rows.extend(pl)
            all_recv, last_rd = True, None
            if approved:
                due = d + dt.timedelta(days=dd)
                lot1 = due + dt.timedelta(days=int(rng.gauss(mean, sd)))
                share = 1.0 if rng.random() < 0.65 else rng.choice([0.5, 0.6, 0.7])
                for _, it, q, _r in pl:
                    q1 = int(q * share / 6) * 6
                    if lot1 <= TODAY and q1 > 0:
                        rec_id += 1
                        rc_rows.append((rec_id, po_id, iso(lot1), it, q1))
                        last_rd = lot1
                    if q1 < q:
                        all_recv = False
                if share < 1.0 and rng.random() < 0.7:
                    lot2 = lot1 + dt.timedelta(days=rng.randint(5, 18))
                    for _, it, q, _r in pl:
                        q1 = int(q * share / 6) * 6
                        if lot2 <= TODAY:
                            rec_id += 1
                            rc_rows.append((rec_id, po_id, iso(lot2), it, q - q1))
                            last_rd = lot2
                    all_recv = lot2 <= TODAY
                if lot1 > TODAY:
                    all_recv = False
            else:
                all_recv = False
            closed = 1 if (approved and all_recv and last_rd) else 0
            po_rows.append((po_id, f"PU/{d.year % 100}{d.month:02d}/{po_id:04d}", iso(d), sup, dd, verified,
                            approved, closed, iso(last_rd) if closed else None))
        d += dt.timedelta(days=1)
    db.executemany("INSERT INTO purchase_order VALUES (?,?,?,?,?,?,?,?,?)", po_rows)
    db.executemany("INSERT INTO purchase_order_line VALUES (?,?,?,?)", pol_rows)
    db.executemany("INSERT INTO purchase_receipt VALUES (?,?,?,?,?)", rc_rows)

    # ---------------- stock snapshot ----------------
    snap = []
    for it in items:
        weekly = last8.get(it[0], 0) / 8.0
        snap.append((it[0], int(weekly * rng.uniform(0.4, 5.0)), iso(TODAY)))
    db.executemany("INSERT INTO stock_snapshot VALUES (?,?,?)", snap)

    db.commit()
    counts = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("ledger", "item", "sale_order", "challan", "sale_bill", "purchase_order", "tally_voucher")}
    db.close()
    print(f"{name:10s} {counts}")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for n, c in COMPANIES.items():
        build(n, c)
