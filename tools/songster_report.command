#!/bin/bash
# Makes a report of what's wrong, for whoever helps you with Songster. Double-click it,
# or run ./tools/songster_report.command
cd "$(dirname "$0")/.." || exit 1   # the Songster folder: this is in tools/
PY=$(cat .python_path 2>/dev/null)
[ -x "$PY" ] || PY=$(command -v python3)
"$PY" tools/songster_report.py "$@"
