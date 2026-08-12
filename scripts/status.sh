#!/usr/bin/env bash
# status.sh — quick health check
set -euo pipefail
cd "$(dirname "$0")/.."
SRVPORT=${SRVPORT:-8000}
DASHPORT=${DASHPORT:-8501}

echo "--- /healthz ---"
curl -sf "http://localhost:${SRVPORT}/healthz" && echo "  OK" || echo "  FAIL"
echo "--- /readyz  ---"
if curl -sf "http://localhost:${SRVPORT}/readyz" >/tmp/readyz.json; then
  cat /tmp/readyz.json
  echo
else
  echo "  FAIL (server not reachable)"
fi
echo "--- /api/v1/dashboard/metrics ---"
curl -sf "http://localhost:${SRVPORT}/api/v1/dashboard/metrics" || echo "  FAIL"
echo
echo "--- dashboard (8501) ---"
curl -sf "http://localhost:${DASHPORT}/_stcore/health" && echo "  OK" || echo "  FAIL"
