#!/bin/sh
# check.sh [project folder] [--dry-run] [--today YYYY-MM-DD]: runs check_rules.py, and never fails.
# The recheck skill runs this as it loads, and a command that fails at that moment stops the whole
# skill from loading. So whatever goes wrong is printed for Claude to read, and this always exits 0.
# A hook should call check_rules.py itself: it has the exit codes a hook needs.
case "$0" in */*) here="${0%/*}" ;; *) here="." ;; esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "The check did not run: Python 3 (python3) was not found on this machine. No rule was changed."
  exit 0
fi
# -I: nothing from the environment or the project folder (PYTHONPATH, a stray json.py) is imported.
# -B: no __pycache__ is written into the plugin's folder.
python3 -I -B "$here/check_rules.py" "$@" 2>&1 || echo "The check did not finish: the error is shown above."
exit 0
