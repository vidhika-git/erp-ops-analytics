# Project 7: Inventory planning for a handmade paper manufacturing business (Vidhika Industries)

Synthetic data. 18 months of purchases, production batches (with a bill of materials) and sales for 15 raw materials and 23 finished products (gift bags, boxes, hampers, envelopes).

```
python inventory.py     # writes ../../site/data/inventory.json (read by site/demos/07-inventory.html)
```

What it computes
- Stock value by item and FIFO age of every lot (0-30, 31-90, 91-180, 180+ days)
- Reorder point = average daily use (60 days) x lead time + 1.65 x daily spread x sqrt(lead time)
- Suggested order = reorder point + 30 days of use - on hand - on order, rounded up to the minimum order
- Status: Stockout, Low cover (under 3 days), Below reorder, Healthy, Excess cover (over 120 days), Dead stock (no use in 60 days)
- ABC class by yearly consumption value, separately for raw and finished layers
- Stock-outs priced as sales lost, and the 90-day fill rate

Faults planted on purpose: one bag size with a reorder level far too low, seed paper that stopped selling, velvet ribbon bought for a one-off job, jute cord over-bought, and an art-card supplier delay.

Limits: lead times are fixed per item (the real ones vary), demand is simulated, and the safety factor assumes roughly normal daily demand. With real data the first step is checking each item's lead time and unit cost.
