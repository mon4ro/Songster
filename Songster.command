#!/bin/bash
# Starts Songster: double-click it in Finder. The first time, it sets Songster up first.
cd "$(dirname "$0")" || exit 1
PY=$(cat .python_path 2>/dev/null)
if [ -z "$PY" ] || [ ! -x "$PY" ] || [ ! -d lib/applemusic_mcp ]; then
  echo "Songster isn't set up on this Mac yet, so the setup starts first."
  echo
  SONGSTER_FROM_START=1 bash ./setup_wizard.command || exit 1
  PY=$(cat .python_path 2>/dev/null)
  [ -x "$PY" ] || exit 1
fi
exec "$PY" tools/start_songster.py --allow-clicking "$@"
