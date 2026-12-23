#!/usr/bin/env python3
"""Rebuild everything from scratch: dataset -> every pipeline -> JSON the demo pages read.

    python build_all.py            # then:  python -m http.server 8765 --directory site
Open http://127.0.0.1:8765/index.html
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [
    ("synthetic dataset (3 company DBs)", "shared/make_data.py", []),
    ("MCP server guard tests", "projects/01-mcp-erp-server/test_guard.py", []),
    ("MCP recorded session", "projects/01-mcp-erp-server/record_session.py", []),
    ("reporting JSON", "projects/02-erp-reporting-app/build_reports.py", []),
    ("reconciliation JSON", "projects/03-sales-order-reconciliation/reconcile.py", []),
    ("PO monitor JSON", "projects/04-po-monitoring-dashboard/po_monitor.py", []),
    ("RAG: write synthetic docs", "projects/05-rag-chatbot/make_docs.py", []),
    ("RAG: ingest", "projects/05-rag-chatbot/rag.py", ["ingest"]),
    ("RAG: evaluate", "projects/05-rag-chatbot/rag.py", ["eval"]),
    ("forecast JSON", "projects/06-demand-forecasting/forecast.py", []),
    ("inventory JSON (Vidhika Industries)", "projects/07-vidhika-inventory/inventory.py", []),
    ("WhatsApp assistant JSON", "projects/08-whatsapp-ops-assistant/assistant.py", []),
]
for label, script, args in STEPS:
    print(f"\n=== {label}")
    p = ROOT / script
    if p.name == "test_guard.py":                      # the demo page shows this output verbatim
        r = subprocess.run([sys.executable, p.name], cwd=p.parent, capture_output=True, text=True, encoding="utf-8")
        print(r.stdout)
        (ROOT / "site" / "data" / "guard_test.txt").write_text(r.stdout, encoding="utf-8")
    else:
        r = subprocess.run([sys.executable, p.name, *args], cwd=p.parent)
    if r.returncode:
        sys.exit(f"step failed: {label}")
print("\nAll done. Serve with:  python -m http.server 8765 --directory site")
