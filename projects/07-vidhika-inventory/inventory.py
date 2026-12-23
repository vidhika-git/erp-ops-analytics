#!/usr/bin/env python3
"""Inventory planning for a handmade paper manufacturing business (Vidhika Industries): SYNTHETIC data.

Simulates 18 months of raw-material purchases, production batches (bill of materials) and sales,
then does what a stock controller does each week:
  * stock value and FIFO age of every lot
  * reorder point  = average daily use x lead time + safety stock (from the day-to-day spread)
  * suggested order = reorder point + 30 days of use - on hand - on order, rounded up to the minimum order
  * status: Stockout / Below reorder / Healthy / Excess cover / Dead stock
  * ABC class by yearly consumption value
  * stock-outs with lost sales, fill rate over the last 90 days

Five faults are planted on purpose so the report has something to find: a supplier delay on art card, a finished item with a
reorder level set too low, velvet ribbon bought for a one-off job, jute cord over-bought, and seed paper that stopped selling.

Standard library only.   python inventory.py  ->  ../../site/data/inventory.json
"""
import json
import math
import random
from collections import defaultdict, deque
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "site" / "data" / "inventory.json"
TODAY = date(2026, 12, 23)
DAYS = 548
START = TODAY - timedelta(days=DAYS)
rnd = random.Random(7)

# code, name, unit, cost per unit (Rs), lead days, min order qty
RAW = [
    ("R01", "Kraft paper 120 gsm", "kg", 92, 7, 200), ("R02", "Art card 250 gsm", "kg", 118, 9, 200),
    ("R03", "Handmade cotton paper", "kg", 260, 12, 100), ("R04", "Jute cord", "m", 3.2, 5, 1000),
    ("R05", "Satin ribbon", "m", 4.5, 8, 1000), ("R06", "Cotton handle tape", "m", 2.8, 6, 1000),
    ("R07", "Metal eyelets", "pcs", 0.35, 10, 5000), ("R08", "Water-based glue", "kg", 140, 4, 50),
    ("R09", "Foil and ink", "kg", 620, 14, 10), ("R10", "Corrugated board 3-ply", "sheet", 18, 6, 500),
    ("R11", "Tissue paper", "sheet", 1.4, 7, 2000), ("R12", "Poly outer sleeve", "pcs", 1.1, 5, 2000),
    ("R13", "Brand sticker", "pcs", 0.8, 9, 5000), ("R14", "Seed paper", "kg", 340, 15, 50),
    ("R15", "Velvet ribbon", "m", 9, 12, 500),
]
RAWD = {r[0]: dict(code=r[0], name=r[1], unit=r[2], cost=r[3], lead=r[4], moq=r[5]) for r in RAW}

# finished goods: (name, paper code, kg of paper per piece, handle m, price, daily demand, extras)
FG = []
for mat, pc, mult, pr in (("Kraft", "R01", 1.0, 1.0), ("Art card", "R02", 1.15, 1.45), ("Cotton paper", "R03", 1.1, 2.6)):
    for size, kg, h, base, price in (("S", .045, .35, 9, 28), ("M", .075, .45, 12, 46), ("L", .115, .55, 6, 72)):
        FG.append((f"Gift bag {size} {mat}", pc, kg * mult, h, round(price * pr), base * (0.8 if mat == "Cotton paper" else 1), {"R07": 2, "R08": .004, "R13": 1}))
for mat, pc, mult, pr in (("Art card", "R02", 1.0, 1.0), ("Corrugated", "R10", 0, 0.85)):
    for size, kg, base, price in (("S", .09, 4, 64), ("M", .16, 5, 110), ("L", .26, 2.5, 180)):
        ex = {"R08": .01, "R11": 2, "R13": 1, "R12": 1} | ({"R10": 1.0} if mat == "Corrugated" else {})
        FG.append((f"Gift box {size} {mat}", pc if mat != "Corrugated" else "R02", kg * mult if mat != "Corrugated" else 0.02, 0, round(price * pr), base, ex))
FG += [
    ("Hamper box with ribbon", "R02", .34, 0, 240, 2.2, {"R05": 1.6, "R10": 1.0, "R11": 3, "R13": 2}),
    ("Hamper tray set", "R10", 0, 0, 160, 1.6, {"R10": 2.0, "R11": 2, "R13": 1}),
    ("Envelope C5 Cotton", "R03", .012, 0, 14, 20, {"R08": .001}),
    ("Envelope C5 Kraft", "R01", .01, 0, 8, 26, {"R08": .001}),
    ("Envelope DL Cotton", "R03", .01, 0, 12, 14, {"R08": .001}),
    ("Wedding invite folder", "R03", .06, 0, 58, 3, {"R05": .6, "R09": .002}),
    ("Jute-tie gift bag M", "R01", .08, .45, 52, 4, {"R04": .8, "R07": 2, "R13": 1}),
    ("Seed paper tag set", "R14", .015, 0, 38, 2.5, {"R04": .5}),
]
FGD = {}
for i, (name, pc, kgp, h, price, base, ex) in enumerate(FG, 1):
    bom = {}
    if kgp: bom[pc] = bom.get(pc, 0) + kgp
    if h: bom["R06"] = bom.get("R06", 0) + h
    for k, v in ex.items(): bom[k] = bom.get(k, 0) + v
    cost = sum(RAWD[k]["cost"] * v for k, v in bom.items()) + 4.0   # + conversion labour
    FGD[f"F{i:02d}"] = dict(code=f"F{i:02d}", name=name, unit="pcs", price=price, base=base, bom=bom, cost=round(cost, 2), lead=5, moq=10)
LOW_ROP = "F02"          # reorder level set far too low
DEAD_FG = [k for k, v in FGD.items() if v["name"] == "Seed paper tag set"][0]


def season(d):
    m = d.month
    f = {10: 1.9, 11: 1.8, 12: 1.15, 1: 1.3, 2: 1.2, 3: .9, 4: .75, 5: .75, 6: .8, 7: .85, 8: 1.0, 9: 1.2}[m]
    return f * (1.18 if d.weekday() < 5 else .7)


# ---------------------------------------------------------------- simulation
class Item:
    def __init__(s, d, init):
        s.d = d; s.lots = deque([(START, init)]) if init else deque(); s.onorder = []   # (arrive, qty)
        s.out_hist = []; s.last_out = START


raw = {k: Item(v, 0) for k, v in RAWD.items()}
fg = {k: Item(v, 0) for k, v in FGD.items()}
for k, it in fg.items():
    it.lots.append((START, round(it.d["base"] * 25)))
weekly = defaultdict(lambda: {"sales": 0, "prod": 0})
so = defaultdict(lambda: {"days": 0, "units": 0, "value": 0.0, "last": None})
fill_dem = defaultdict(float); fill_got = defaultdict(float)
wip = []   # (arrive, code, qty)
raw_use_est = {k: 0.0 for k in RAWD}
for k, f in FGD.items():
    for rk, q in f["bom"].items(): raw_use_est[rk] += f["base"] * q * 1.25


def onhand(it): return sum(q for _, q in it.lots)


for k, it in raw.items():                                   # opening stock: about 40 days of use; seed paper bought in bulk
    it.lots.append((START, 120 if k == "R14" else math.ceil(raw_use_est[k] * 40)))


def take(it, qty, today):
    got = 0.0
    while qty > 1e-9 and it.lots:
        dte, q = it.lots[0]; t = min(q, qty); got += t; qty -= t
        if q - t < 1e-9: it.lots.popleft()
        else: it.lots[0] = (dte, q - t)
    if got: it.last_out = today
    return got


for n in range(DAYS):
    day = START + timedelta(days=n); wk = (day - timedelta(days=day.weekday())).isoformat()
    # arrivals
    for it in list(raw.values()) + list(fg.values()):
        for a in [a for a in it.onorder if a[0] <= day]:
            it.lots.append((day, a[1])); it.onorder.remove(a)
    for a in [a for a in wip if a[0] <= day]:
        fg[a[1]].lots.append((day, a[2])); weekly[wk]["prod"] += a[2]; wip.remove(a)
    # sales
    for k, it in fg.items():
        f = it.d; mean = f["base"] * season(day)
        if k == DEAD_FG and n > 200: mean = 0
        dem = max(0, round(rnd.gauss(mean, math.sqrt(mean + .1) * 1.1))) if mean else 0
        if not dem: it.out_hist.append(0); continue
        got = take(it, dem, day); it.out_hist.append(got)
        weekly[wk]["sales"] += got
        if n >= DAYS - 90: fill_dem[k] += dem; fill_got[k] += got
        if got < dem:
            s = so[k]; s["days"] += 1; s["units"] += dem - got; s["value"] += (dem - got) * f["price"]; s["last"] = day.isoformat()
    # production decisions (every day)
    for k, it in fg.items():
        f = it.d; avg = f["base"] * 1.25
        rop = avg * (f["lead"] + 4) * (0.35 if k == LOW_ROP else 1.0)
        pipeline = sum(q for a, c, q in wip if c == k)
        if k == DEAD_FG and n > 230: continue
        if onhand(it) + pipeline <= rop:
            qty = math.ceil(avg * 16 / 10) * 10
            need = {rk: q * qty for rk, q in f["bom"].items()}
            ok = min([onhand(raw[rk]) / v for rk, v in need.items() if v] + [1.0])
            qty = int(qty * ok // 10 * 10)
            if qty >= 10:
                for rk in need: take(raw[rk], f["bom"][rk] * qty, day)
                wip.append((day + timedelta(days=f["lead"] + rnd.randint(0, 2)), k, qty))
    # raw use history + purchasing
    if n == 100: raw["R15"].onorder.append((day + timedelta(days=12), 3000))   # velvet ribbon bought for a one-off order, never used again
    for k, it in raw.items():
        d = it.d
        use_today = sum(it.out_hist[-1:]) if it.out_hist else 0
        rop = raw_use_est[k] * (d["lead"] + 5)
        if k == "R14" and n > 230: rop = 0
        pending = sum(q for _, q in it.onorder)
        if onhand(it) + pending <= rop and rop > 0:
            qty = max(d["moq"], math.ceil(raw_use_est[k] * 35 / d["moq"]) * d["moq"])
            if k == "R04" and n == 250: qty = 12000                 # over-bought jute cord
            delay = rnd.randint(0, 2)
            if k == "R02" and 400 <= n <= 440: delay += 28          # supplier delay episode
            it.onorder.append((day + timedelta(days=d["lead"] + delay), qty))
    # raw consumption is applied when production starts; record daily raw outflow from lots' last_out for ageing/dead logic
    for k, it in raw.items(): it.out_hist.append(0)

# ---------------------------------------------------------------- analysis
def lot_age_buckets(it):
    b = {"0-30": 0.0, "31-90": 0.0, "91-180": 0.0, "180+": 0.0}
    for dte, q in it.lots:
        a = (TODAY - dte).days; v = q * it.d["cost"]
        b["0-30" if a <= 30 else "31-90" if a <= 90 else "91-180" if a <= 180 else "180+"] += v
    return b


# usage per day over the last 60 days (raw usage reconstructed from finished-goods sales x BOM)
use60 = defaultdict(float)
sales60 = {}
for k, it in fg.items():
    h = it.out_hist[-60:]; sales60[k] = h; use60[k] = sum(h) / 60
    for rk, q in it.d["bom"].items(): use60[rk] += sum(h) / 60 * q
sd = {}
for k, h in sales60.items():
    m = sum(h) / len(h); sd[k] = math.sqrt(sum((x - m) ** 2 for x in h) / len(h))
for rk in raw:
    var = 0.0
    for k, it in fg.items():
        q = it.d["bom"].get(rk, 0)
        if q: var += (q * sd[k]) ** 2
    sd[rk] = math.sqrt(var)

items = []
for coll, kind in ((raw, "Raw material"), (fg, "Finished")):
    for k, it in coll.items():
        d = it.d; oh = onhand(it); oo = sum(q for _, q in it.onorder) + (sum(q for a, c, q in wip if c == k) if kind == "Finished" else 0)
        u = use60[k]; lead = d["lead"]; safety = 1.65 * sd[k] * math.sqrt(lead); rop = u * lead + safety
        cover = oh / u if u > .0001 else None
        sugg = max(0, rop + 30 * u - oh - oo); moq = d["moq"]; sugg = math.ceil(sugg / moq) * moq if sugg > 0 else 0
        idle = (TODAY - it.last_out).days if kind == "Finished" else None
        if kind == "Raw material":
            idle = 999 if u < .0001 else 0
        dead = (u < .0001) and oh > 0
        status = ("Dead stock" if dead else "Stockout" if oh <= 0 else "Low cover" if cover is not None and cover < 3 else "Below reorder" if oh + oo < rop else "Excess cover" if cover and cover > 120 else "Healthy")
        age = lot_age_buckets(it)
        items.append(dict(code=k, name=d["name"], type=kind, unit=d["unit"], onhand=round(oh, 1), onorder=round(oo, 1), cost=round(d["cost"], 2),
                          value=round(oh * d["cost"]), use_day=round(u, 2), lead=lead, rop=round(rop, 1), cover=None if cover is None else round(cover, 1),
                          status=status, suggest=round(sugg), idle=idle, age={a: round(v) for a, v in age.items()},
                          annual=round(u * 365 * d["cost"])))
# ABC by annual consumption value (finished goods valued at cost, raw at cost, separately)
for kind in ("Raw material", "Finished"):
    grp = sorted([i for i in items if i["type"] == kind], key=lambda i: -i["annual"]); tot = sum(i["annual"] for i in grp) or 1; cum = 0
    for i in grp:
        cum += i["annual"]; i["abc"] = "A" if cum - i["annual"] < .8 * tot else "B" if cum - i["annual"] < .95 * tot else "C"
        i["cum_pct"] = round(100 * cum / tot, 1)
abc = []
for kind in ("Raw material", "Finished"):
    for c in "ABC":
        g = [i for i in items if i["type"] == kind and i["abc"] == c]
        abc.append(dict(type=kind, cls=c, skus=len(g), stock_value=sum(i["value"] for i in g), annual=sum(i["annual"] for i in g)))
ageing = [dict(bucket=b, value=sum(i["age"][b] for i in items)) for b in ("0-30", "31-90", "91-180", "180+")]
wk_rows = sorted(weekly.items())[-53:-1]
stockouts = sorted([dict(code=k, name=FGD[k]["name"], days=s["days"], lost_units=round(s["units"]), lost_value=round(s["value"]), last=s["last"]) for k, s in so.items() if s["days"] >= 3],
                   key=lambda r: -r["lost_value"])[:12]
dem = sum(fill_dem.values()); got = sum(fill_got.values())
tot_val = sum(i["value"] for i in items)
kpis = dict(skus=len(items), stock_value=tot_val, raw_value=sum(i["value"] for i in items if i["type"] == "Raw material"),
            fg_value=sum(i["value"] for i in items if i["type"] == "Finished"),
            below=sum(i["status"] in ("Below reorder", "Stockout", "Low cover") for i in items), stockouts_now=sum(i["status"] == "Stockout" for i in items),
            dead_value=sum(i["value"] for i in items if i["status"] == "Dead stock"), excess_value=sum(i["value"] for i in items if i["status"] == "Excess cover"),
            old_value=ageing[3]["value"], fill_rate=round(100 * got / dem, 1) if dem else None,
            order_value=round(sum(i["suggest"] * i["cost"] for i in items)))
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(dict(asof=TODAY.isoformat(), kpis=kpis, items=items, abc=abc, ageing=ageing,
                               weekly=[dict(week=w, sales=r["sales"], prod=r["prod"]) for w, r in wk_rows], stockouts=stockouts,
                               method=dict(rop="average daily use over 60 days x lead time + 1.65 x daily spread x sqrt(lead time)",
                                           suggest="reorder point + 30 days of use - on hand - on order, rounded up to the minimum order",
                                           cover_excess=120, dead="no use in the last 60 days with stock on hand")), indent=1), encoding="utf-8")
print(f"{len(items)} SKUs  stock value Rs {tot_val:,}  below reorder {kpis['below']}  dead Rs {kpis['dead_value']:,}  excess Rs {kpis['excess_value']:,}  fill rate {kpis['fill_rate']}%")
from collections import Counter
print(Counter(i["status"] for i in items)); print("stockouts:", [(s["name"], s["days"]) for s in stockouts[:5]])
