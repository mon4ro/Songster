#!/bin/bash
# Updates Songster to its newest version. Double-click it, or run ./update_songster.command
cd "$(dirname "$0")" || exit 1
PY=$(cat .python_path 2>/dev/null)
[ -x "$PY" ] || PY=$(command -v python3)
"$PY" update_songster.py "$@"
