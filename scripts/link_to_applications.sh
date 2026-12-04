#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_SRC="$ROOT/Global Career Radar.app"
DEST_DIR="$HOME/Applications"
DEST_LINK="$DEST_DIR/Global Career Radar.app"

mkdir -p "$DEST_DIR"
ln -sfn "$APP_SRC" "$DEST_LINK"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP_SRC"
mdimport "$APP_SRC"
echo "Linked $DEST_LINK -> $APP_SRC"
