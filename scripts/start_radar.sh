#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT/data/radar.pid"
LOG_FILE="$ROOT/data/radar.log"

mkdir -p "$ROOT/data"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Global Career Radar is already running (PID $(cat "$PID_FILE")) at http://127.0.0.1:8000"
  exit 0
fi

cd "$ROOT"
nohup "$ROOT/backend/.venv/bin/uvicorn" backend.app.main:app --host 0.0.0.0 --port 8000 </dev/null > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"
sleep 2
echo "Started Global Career Radar (PID $(cat "$PID_FILE")) -> http://127.0.0.1:8000"
