# 4 · Purchase-order monitoring dashboard

`po_monitor.py` derives each PO's stage from the ERP flags (verified → approved → part received → closed), computes due date = PO date + delivery days, and builds: pipeline counts, late POs (1-120 days), stale POs (>120 days: close or cancel, not chase), POs due in 7 days, POs stuck before approval for more than 3 days, and a supplier scorecard (on-time rate, average delay, open value).

On time = the last receipt came within 1 day of the due date, measured on closed POs only. Page: `site/demos/04-po-monitor.html`.

Natural next step (not built): a scheduled message listing POs due in the next N days and those newly late.
