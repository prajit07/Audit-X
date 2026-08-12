#!/usr/bin/env bash
# start_all.sh — foreground launcher: server + dashboard + agent (Ctrl-C to stop)
# Windows users: use start_all.bat or start_all.ps1 instead.
set -euo pipefail

cd "$(dirname "$0")/.."

PY=${PY:-python}
SRVPORT=${SRVPORT:-8000}
DASHPORT=${DASHPORT:-8501}
HOST=${HOST:-127.0.0.1}

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[+] .env created from .env.example"
fi

if [ ! -d .venv ]; then
  echo "[+] Creating virtualenv at .venv"
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/Scripts/activate 2>/dev/null || source .venv/bin/activate
"$PY" -m pip install -q -r requirements.txt

mkdir -p logs

cleanup() {
  echo
  echo "[+] Stopping..."
  kill 0 2>/dev/null || true
}
trap cleanup INT TERM

"$PY" server.py                              > logs/server.log    2>&1 &
echo "[+] server     pid=$!   http://localhost:${SRVPORT}"

sleep 2

GRC_SERVER_URL="http://localhost:${SRVPORT}" \
  "$PY" -m streamlit run dashboard.py \
    --server.port "${DASHPORT}" --server.address "${HOST}" \
    > logs/dashboard.log 2>&1 &
echo "[+] dashboard  pid=$!   http://localhost:${DASHPORT}"

GRC_SERVER_URL="http://localhost:${SRVPORT}" GRC_AGENT_ID=Agent_01 \
  "$PY" agent.py > logs/agent.log 2>&1 &
echo "[+] agent      pid=$!  (Ctrl-C to stop)"

echo
echo "  Logs:"
echo "    tail -f logs/server.log"
echo "    tail -f logs/dashboard.log"
echo "    tail -f logs/agent.log"
echo
echo "  Open http://localhost:${DASHPORT} for the dashboard."
echo
wait
