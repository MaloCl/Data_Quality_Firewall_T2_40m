#!/usr/bin/env bash
# One-command demo (README step 3). Owner: Custodian.
#   bash scripts/demo.sh                 reset the database, ingest the 7 days, open the dashboard
#   bash scripts/demo.sh --no-dashboard  same, without launching Streamlit
# Windows PowerShell: scripts\demo.ps1
set -euo pipefail
cd "$(dirname "$0")/.."

# Use the project virtualenv if there is one (.venv or venv, Linux/macOS or Windows layout).
PY=""
for candidate in .venv/bin/python venv/bin/python .venv/Scripts/python.exe venv/Scripts/python.exe; do
  if [ -x "$candidate" ]; then PY="$candidate"; break; fi
done
if [ -z "$PY" ]; then PY="$(command -v python3 || command -v python)"; fi
echo "Python: $PY"

"$PY" scripts/run_7_days.py

if [ "${1:-}" = "--no-dashboard" ]; then exit 0; fi
if [ -f app/dashboard.py ]; then
  echo "Opening the dashboard on http://localhost:8501 (Ctrl+C to stop)"
  "$PY" -m streamlit run app/dashboard.py
else
  echo "app/dashboard.py not delivered yet (Quality & Privacy): dashboard skipped."
fi
