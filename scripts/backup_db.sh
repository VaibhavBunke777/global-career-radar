#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB="$ROOT/data/career_radar.db"
BACKUP_DIR="$ROOT/backups"
mkdir -p "$BACKUP_DIR"

if [[ ! -f "$DB" ]]; then
  echo "Database not found at $DB"
  exit 1
fi

STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="$BACKUP_DIR/career_radar_$STAMP.db"
sqlite3 "$DB" ".backup '$OUT'"
echo "Created consistent SQLite backup: $OUT"
