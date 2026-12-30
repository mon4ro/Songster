#!/bin/bash
# Starts Songster. Double-click it in Finder, or run ./Songster.command in Terminal.
cd "$(dirname "$0")" || exit 1
PY=$(cat .python_path 2>/dev/null)
if [ -z "$PY" ] || [ ! -x "$PY" ] || [ ! -d lib/applemusic_mcp ]; then
  echo "Songster isn't set up on this Mac yet. Run ./setup_wizard.command first."
  exit 1
fi
exec "$PY" start_songster.py --allow-clicking "$@"
