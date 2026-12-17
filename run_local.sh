#!/usr/bin/env bash
# Run without Docker: SQLite + FastAPI + Vite. Needs Python 3.11+ and Node 20+.
set -e
cd "$(dirname "$0")"
[ -d data/tables ] || { echo "Put the data pack's tables/ and bonus/ folders in ./data first."; exit 1; }
python3 -m pip install -q -r backend/requirements.txt
(cd backend && python3 -m app.load)
(cd backend && python3 -m uvicorn app.main:app --port 8000) &
API=$!
trap "kill $API" EXIT
(cd frontend && npm install --no-audit --no-fund --silent && npx vite --port 5173)
