# Vidhika Jain · Portfolio (demo source)

This repo holds the source and generated-data demos behind my portfolio site, a walk-around of three rooms: **Data Studio**, **Automation Lab** and **Finance Desk**. Eight demo projects built around the operations of an apparel wholesale business and a handmade-paper manufacturer (sale orders, dispatch challans, bills, purchase orders, receivables, accounts postings, three company databases). Every project runs end-to-end on a **synthetic dataset**; no real company data is included anywhere.

| # | Project | What it shows | Folder |
|---|---|---|---|
| 1 | Claude MCP ERP integration | AI agent over live business data, safely read-only | `projects/01-mcp-erp-server` |
| 2 | ERP reporting application | Internal tools / automation | `projects/02-erp-reporting-app` |
| 3 | Sales-order reconciliation | Business problem-solving, exception-driven | `projects/03-sales-order-reconciliation` |
| 4 | PO monitoring dashboard | Operational automation | `projects/04-po-monitoring-dashboard` |
| 5 | RAG chatbot | LLM application with citations, refusal and evaluation | `projects/05-rag-chatbot` |
| 6 | Demand forecasting tool | Predictive analytics with honest backtesting | `projects/06-demand-forecasting` |
| 7 | Inventory control (Vidhika Industries) | Reorder points, FIFO ageing, ABC, dead stock | `projects/07-vidhika-inventory` |
| 8 | WhatsApp operations assistant | Bill/payment messages, team & supplier nudges, owner Q&A | `projects/08-whatsapp-ops-assistant` |

On the site, 3 + 4 appear as one project (*Sales & Purchase Control*) and 6 + 7 as another (*Demand & Inventory Planning*); the code folders stay separate.

## Run it

```powershell
pip install "mcp<2"          # only project 1 needs a dependency; everything else is the standard library
python build_all.py          # generates data, runs tests, builds every JSON
python -m http.server 8765 --directory site
```
Open <http://127.0.0.1:8765/index.html>.

## Layout
```
shared/make_data.py     synthetic ERP-shaped data (3 companies, 2024-2026, injected faults)
data/*.db               generated SQLite databases (git-ignore these)
projects/NN-*/          source for each project (+ its own README)
site/                   static portfolio + 8 demo pages + screenshots; site/data holds pipeline output
```
`site/` is self-contained and holds only synthetic output, so it is safe to publish as-is (Vercel, GitHub Pages, Netlify).

## What is real and what is not
- **Real and tested here:** the MCP server (driven by a real MCP client; 11 safety checks), all pipelines, BM25 retrieval and its evaluation, the forecasting backtests, every demo page.
- **Stand-ins:** SQLite replaces SQL Server. The production shape is identical; the connection function and a few SQL dialect details (date functions) change. That adaptation was not tested against SQL Server.
- **Illustrative:** the one-line "assistant" answers on the MCP page are templated from real tool results. The optional Claude generation path in `rag.py ask --llm` needs your own API key and was not run for this demo.
- **Eval caveat:** the RAG refusal threshold was tuned on the same 25 questions it is scored on, so those numbers are optimistic.

## Adapting to real data
Keep real data out of this repo. Point `connect()` in `projects/01-mcp-erp-server/server.py` at a read-only login, and the pipelines' queries at your real table names. Share only sanitised screenshots.
