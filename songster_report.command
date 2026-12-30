#!/bin/bash
# Makes a report of what's wrong, for whoever helps you with Songster. Double-click it,
# or run ./songster_report.command
cd "$(dirname "$0")" || exit 1
PY=$(cat .python_path 2>/dev/null)
[ -x "$PY" ] || PY=$(command -v python3)
"$PY" songster_report.py "$@"
