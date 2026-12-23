# 3 · Sales-order reconciliation

`reconcile.py` follows each order through challan (dispatch), bill and accounts voucher, and emits **exceptions** with a reason code, severity, value and suggested action.

| Code | Meaning |
|---|---|
| R1 | Approved order past its delivery promise, nothing dispatched, still open |
| R2 | Challan with no bill after the grace period |
| R3 | Billed quantity above dispatched quantity |
| R4 | Bill raised after the order was closed |
| R5 | Large bill with no order or challan (counter sales under ₹30,000 are normal) |
| R6 | Bill never posted as an accounts voucher |
| R7 | Voucher amount differs from the bill by more than ₹1 |
| R8 | Partly dispatched, still open long after the promise |

Tunables at the top of the file: bill grace days, amount tolerance, working window (180 days; older exceptions are counted, not listed), direct-bill floor.

The dataset injects a known rate of each fault, so the output can be checked against what was planted. Scores like "found X of Y" were not computed in this demo; add that if you want recall numbers.
