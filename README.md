# Destila · Plan Readiness Score

**How much of this month's plan will really get built, and what should we chase first to raise it?**

December 2026, as of 15 Dec: **39%** of the ₹22.80 Cr plan is expected to be built by 31 Dec. Top action: *Approve PO-4785 (Manish Gupta)*, which brings back ₹1.30 Cr (+5.7 pts).

## Run it

The data pack is not in this repo. Copy its `tables/` and `bonus/` folders into `./data/` first:

```
data/tables/*.csv
data/bonus/value_chain_inbox.csv
```

**One command (Docker):**

```bash
docker compose up --build
```

Open http://localhost:8080 (API on http://localhost:8000/docs). Postgres, the API and the web app start together, and the CSVs are loaded into Postgres on first start.

**Without Docker** (Python 3.11+, Node 20+; uses SQLite):

```bash
./run_local.sh        # then open http://localhost:5173
```

**Tests:**

```bash
cd backend && pip install -r requirements.txt && python -m pytest -q   # 23 tests
```

## What is where

| Path | What |
|---|---|
| `backend/app/load.py` | CSV → database, every data-cleaning rule, writes `data_issues` |
| `backend/app/engine/supplier.py` | Supplier delay curves (Kaplan–Meier with open POs), approval waits, rejections |
| `backend/app/engine/model.py` | The score: supply per order and part, 500-run month simulation, explanations, chase list |
| `backend/app/engine/outcome.py` | Builds matched to plan lines (first in, first out) |
| `backend/app/engine/backtest.py` | Back-test at 1 Nov and 1 Dec, five model versions |
| `backend/app/views.py`, `main.py` | API (FastAPI) |
| `backend/tests/` | Maths tests, data tests, no-leakage test, API tests |
| `frontend/src/pages/` | Month · Drill down · Chase list · What-if · Back-test · Data issues · Inbox |
| `docs/` | Parameters, data notes, back-test, AI usage |

## API

| Endpoint | Returns |
|---|---|
| `GET /api/summary?as_of=2026-12-15&month=2026-12` | Month score, value at risk, days, orders, products, customers, every plan line |
| `GET /api/line/{plan_line_id}` | Parts for a line: stock, POs, chance of arriving, supplier record |
| `GET /api/chase` | Ranked actions with owner and value brought back |
| `POST /api/whatif` | `{"overrides":[{"type":"po_line_arrives","po_line_id":"PO-4785-1","date":"2026-12-16"}]}` → before / after |
| `GET /api/backtest` | 1 Nov and 1 Dec results, calibration, version comparison |
| `GET /api/data-issues`, `GET /api/inbox`, `GET /api/suppliers` | as named |

Every endpoint takes `as_of` (any date from 2026-10-05) and `month` (2026-10 … 2027-01).
