# 6 · Demand forecasting tool

`forecast.py` (standard library only) builds weekly units per category from bill lines, compares three models with two rolling 13-week backtests, forecasts 8 weeks ahead, and turns the result into reorder suggestions.

Models: seasonal naive (same week last year), 4-week moving average, additive Holt-Winters with a small grid search. A model is used only if it beats the best baseline by at least 3% WAPE; otherwise the baseline stays ("keep it simple").

Result on the synthetic data: Holt-Winters wins for Gown, Lehenga and Saree (the strongly seasonal categories); the moving average wins for Kurti, Dupatta and Co-ord Set. Weekly WAPE is 22-53% because weekly demand is noisy; intervals are widened accordingly.

Reorder rule for an item over 4 weeks: `forecast × item share of category (last 26 weeks) − stock − open PO quantity`, rounded up to packs of 6. Limits: category shares ignore new designs (cold start), and sales are used as a proxy for demand (stock-outs are not corrected).
