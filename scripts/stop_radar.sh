#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT/data/radar.pid"

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID"
    echo "Stopped Global Career Radar (PID $PID)"
  fi
  rm -f "$PID_FILE"
fi

# Also clean up any detached uvicorn running backend.app.main:app
PIDS="$(pgrep -f "uvicorn backend.app.main:app" || true)"
if [[ -n "$PIDS" ]]; then
  echo "$PIDS" | xargs kill 2>/dev/null || true
  echo "Stopped background uvicorn process(es): $PIDS"
fi
