#!/usr/bin/env bash
# stop_all.sh — kill server, dashboard, agent processes from `make start`
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .pids ]; then
  while read -r pid; do
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" && echo "[-] killed $pid"
    else
      echo "[!] pid $pid not running"
    fi
  done < .pids
  rm -f .pids
else
  echo "[!] no .pids file; trying port-based fallback"
fi

# Port-based fallback: free up 8000 and 8501 if anything is still bound
if command -v lsof >/dev/null 2>&1; then
  for port in 8000 8501; do
    pids=$(lsof -ti tcp:"$port" 2>/dev/null || true)
    if [ -n "$pids" ]; then
      echo "$pids" | xargs -r kill && echo "[-] freed port $port"
    fi
  done
fi
