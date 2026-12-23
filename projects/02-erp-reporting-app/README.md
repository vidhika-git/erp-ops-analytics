# 2 · ERP reporting application

`build_reports.py` is the nightly job: it reads each company database (read-only) and writes `site/data/reports.json`. The viewer is `site/demos/02-reporting.html` (filters, tabs, CSV export).

Reports per company: sales per day (30 days), weekly register (12 weeks), top parties (90 days), recent bill register, dues bucketed as due in 0-2 days / 3-5 days / not yet due / overdue 1-30 / 31-60 / 60+, and outstanding split by collector (the follow-up lists).

Re-running rewrites the output file, so it is idempotent. To push to Google Sheets instead of a web page, replace the final `write_text` with a Sheets API call that overwrites a fixed range (not implemented in this demo).
