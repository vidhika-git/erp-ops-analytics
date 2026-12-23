#!/usr/bin/env python3
"""Demand forecasting: weekly units per category -> best model per category -> reorder suggestions.

Pure standard library (no numpy / statsmodels needed), so it runs anywhere.

Models compared with rolling-origin backtests (2 folds x 13 weeks held out):
  seasonal_naive   same week last year (m=52)
  moving_avg       mean of the last 4 weeks
  holt_winters     additive level + trend + 52-week seasonality, parameters grid-searched on the training window
A model is only used for a category if it beats the best simple baseline on held-out WAPE;
otherwise the baseline is kept ('keep it simple' rule).

Reorder suggestion for an item over the next 4 weeks:
  need = category forecast x item's share of the category (last 26 weeks) - stock on hand - open PO qty
Usage: python forecast.py
"""
import datetime as dt
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / ".." / ".." / "data" / "company_a.db"
OUT = HERE / ".." / ".." / "site" / "data" / "forecast.json"
TODAY = dt.date(2026, 12, 23)
START = dt.date(2024, 1, 1)                    # a Monday
M = 52
HORIZON = 8
FOLDS = (26, 13)                                # weeks held out, counted from the end


# ------------------------------------------------------------------ models
def seasonal_naive(train, h):
    return [train[len(train) - M + (i % M)] for i in range(h)]


def moving_avg(train, h, k=4):
    v = sum(train[-k:]) / k
    return [v] * h


def hw_fit(y, a, b, g):
    n = len(y)
    s1 = sum(y[:M]) / M
    s2 = sum(y[M:2 * M]) / M
    level, trend = s1, (s2 - s1) / M
    season = [y[i] - s1 for i in range(M)]
    sse = 0.0
    for t in range(M, n):
        f = level + trend + season[t % M]
        e = y[t] - f
        if t >= M:
            sse += e * e
        new_level = a * (y[t] - season[t % M]) + (1 - a) * (level + trend)
        trend = b * (new_level - level) + (1 - b) * trend
        season[t % M] = g * (y[t] - new_level) + (1 - g) * season[t % M]
        level = new_level
    return sse, (level, trend, season, n)


def holt_winters(train, h):
    best = None
    for a in (0.1, 0.2, 0.4):
        for b in (0.0, 0.02, 0.05):
            for g in (0.1, 0.3, 0.5):
                sse, st = hw_fit(train, a, b, g)
                if best is None or sse < best[0]:
                    best = (sse, st, (a, b, g))
    _, (level, trend, season, n), params = best
    return [max(0.0, level + (i + 1) * trend + season[(n + i) % M]) for i in range(h)], params


MODELS = {
    "seasonal_naive": lambda tr, h: (seasonal_naive(tr, h), None),
    "moving_avg": lambda tr, h: (moving_avg(tr, h), None),
    "holt_winters": holt_winters,
}


def wape(actual, fc):
    den = sum(abs(a) for a in actual)
    return sum(abs(a - f) for a, f in zip(actual, fc)) / den if den else float("nan")


def backtest(y):
    res = {k: [] for k in MODELS}
    resid = []
    for hold in FOLDS:
        tr, te = y[:-hold], y[-hold:][:13]
        for k, fn in MODELS.items():
            fc, _ = fn(tr, len(te))
            res[k].append(wape(te, fc))
            if k == "holt_winters":
                resid += [a - f for a, f in zip(te, fc)]
    score = {k: sum(v) / len(v) for k, v in res.items()}
    sigma = math.sqrt(sum(r * r for r in resid) / max(1, len(resid)))
    return score, sigma


# ------------------------------------------------------------------ data
def load():
    con = sqlite3.connect(f"file:{DB.resolve().as_posix()}?mode=ro", uri=True)
    last_full_monday = TODAY - dt.timedelta(days=TODAY.weekday() + 7)
    n_weeks = (last_full_monday - START).days // 7 + 1
    series = defaultdict(lambda: [0.0] * n_weeks)
    item_units = defaultdict(lambda: [0.0] * n_weeks)
    for date, cat, item, qty in con.execute(
            "SELECT b.bill_date, i.category, i.id, l.qty FROM sale_bill b JOIN sale_bill_line l ON l.bill_id=b.id "
            "JOIN item i ON i.id=l.item_id"):
        w = (dt.date.fromisoformat(date) - START).days // 7
        if 0 <= w < n_weeks:
            series[cat][w] += qty
            item_units[item][w] += qty
    items = {r[0]: (r[1], r[2], r[3]) for r in con.execute("SELECT id, design_code, name, category FROM item")}
    stock = dict(con.execute("SELECT item_id, qty FROM stock_snapshot").fetchall())
    open_po = defaultdict(int)
    for item, q in con.execute("SELECT l.item_id, SUM(l.qty) FROM purchase_order_line l JOIN purchase_order p ON p.id=l.po_id "
                               "WHERE p.approved=1 AND p.closed=0 GROUP BY l.item_id"):
        open_po[item] = q
    for item, q in con.execute("SELECT r.item_id, SUM(r.qty) FROM purchase_receipt r JOIN purchase_order p ON p.id=r.po_id "
                               "WHERE p.approved=1 AND p.closed=0 GROUP BY r.item_id"):
        open_po[item] -= q
    return series, item_units, items, stock, open_po, last_full_monday, n_weeks


def main():
    series, item_units, items, stock, open_po, last_monday, n = load()
    out = {"as_of": TODAY.isoformat(), "weeks": n, "horizon": HORIZON, "categories": {}, "reorder": []}
    cat_fc = {}
    for cat, y in sorted(series.items()):
        score, sigma = backtest(y)
        baseline = min(("seasonal_naive", "moving_avg"), key=lambda k: score[k])
        best = "holt_winters" if score["holt_winters"] < score[baseline] * 0.97 else baseline
        fc, params = MODELS[best](y, HORIZON)
        fc_base, _ = MODELS[baseline](y, HORIZON)
        cat_fc[cat] = fc
        week0 = last_monday + dt.timedelta(days=7)
        hist = [{"w": (START + dt.timedelta(days=7 * i)).isoformat(), "y": round(v)} for i, v in enumerate(y)][-104:]
        out["categories"][cat] = {
            "history": hist,
            "forecast": [{"w": (week0 + dt.timedelta(days=7 * i)).isoformat(), "y": round(v),
                          "lo": round(max(0, v - 1.28 * sigma * (1 + 0.04 * i))), "hi": round(v + 1.28 * sigma * (1 + 0.04 * i))}
                         for i, v in enumerate(fc)],
            "baseline_forecast": [round(v) for v in fc_base],
            "backtest_wape": {k: round(v * 100, 1) for k, v in score.items()},
            "baseline": baseline, "chosen": best, "hw_params": params, "sigma": round(sigma),
            "improvement_vs_baseline_pct": round((score[baseline] - score[best]) / score[baseline] * 100, 1) if score[baseline] else 0,
        }
        print(f"{cat:<11} WAPE%  " + "  ".join(f"{k}={v*100:5.1f}" for k, v in score.items()) + f"  -> {best}")

    # reorder suggestions (next 4 weeks)
    for item, (code, name, cat) in items.items():
        recent = sum(item_units[item][-26:])
        total_cat = sum(sum(item_units[i][-26:]) for i, (_, _, c) in items.items() if c == cat) or 1
        share = recent / total_cat
        need4 = sum(cat_fc[cat][:4]) * share
        on_hand, on_order = stock.get(item, 0), max(0, open_po.get(item, 0))
        suggest = max(0, math.ceil((need4 - on_hand - on_order) / 6) * 6)
        out["reorder"].append({"code": code, "name": name, "category": cat, "forecast_4w": round(need4), "stock": on_hand,
                               "open_po": on_order, "suggested_order": suggest,
                               "weeks_cover": round(on_hand / (need4 / 4), 1) if need4 else None})
    out["reorder"].sort(key=lambda r: -r["suggested_order"])
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("reorder lines needing stock:", sum(1 for r in out["reorder"] if r["suggested_order"] > 0))


if __name__ == "__main__":
    main()
