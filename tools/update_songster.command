#!/bin/bash
# Updates Songster to its newest version. Double-click it, or run ./tools/update_songster.command
cd "$(dirname "$0")/.." || exit 1   # the Songster folder: this is in tools/
PY=$(cat .python_path 2>/dev/null)
[ -x "$PY" ] || PY=$(command -v python3)
"$PY" tools/update_songster.py "$@"
